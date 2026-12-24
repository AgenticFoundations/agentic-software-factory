import math
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from uuid import UUID

import structlog
from asf_contracts.policies import POLICIES
from asf_contracts.project import ProjectSettings
from sqlalchemy import Connection, Engine, Row, select, text, update

from asf_control_plane.agents.service import published_agents
from asf_control_plane.common import ProjectState
from asf_control_plane.errors import ControlPlaneError
from asf_control_plane.projects.entities import ProjectRecord
from asf_control_plane.resources.interface import ProjectRef, Resources, SandboxProvider

log = structlog.stdlib.get_logger(__name__)

# Seconds the reconciler idles between passes.
POLL_SECONDS = 10
# Settled projects, deleted ones included, are checked again this often: resources changed by hand
# are put back, and any left behind after a delete are removed.
RECHECK_SECONDS = 300
# Failed attempts back off exponentially between these: fast recovery from a brief outage, little
# load while something stays broken. Attempts never stop, so a fix elsewhere heals it unaided.
FIRST_RETRY_SECONDS = 30
MAX_RETRY_SECONDS = 300
# Rechecks of settled projects per pass, after all transitions: however many projects there are,
# new work waits behind only a few rechecks. The rest stay due for the next pass.
MAX_RECHECKS_PER_PASS = 10
STOP_TIMEOUT_SECONDS = 15
# Names the Postgres advisory lock that elects the one running reconciler; any number works as
# long as every replica uses the same one.
LEADER_LOCK_KEY = 4_252_033
UNEXPECTED_ERROR = "An unexpected error occurred."
# id, slug, harness_version, max_sandboxes, requirements_draft_timeout_minutes, state and
# state_reason, as read at the start of a pass.
type ProjectRow = Row[UUID, str, str, int, int, ProjectState, str | None]
# Where each state is heading once its resources are in line.
TARGET: dict[ProjectState, ProjectState] = {
    "creating": "active",
    "starting": "active",
    "active": "active",
    "stopping": "stopped",
    "stopped": "stopped",
    "deleting": "deleted",
    "deleted": "deleted",
}


@dataclass(frozen=True)
class Check:
    """When a project is due again; one whose state or wanted resources changed is due at once."""

    state: ProjectState
    ref: ProjectRef
    due_at: float
    failures: int = 0


@contextmanager
def lead(engine: Engine) -> Iterator[Connection | None]:
    """A connection holding the leader lock, or None while another replica holds it.

    Only one replica reconciles, so no two attempts on a project ever overlap.
    """
    with engine.connect() as connection:
        try:
            acquired = connection.scalar(
                text("SELECT pg_try_advisory_lock(:key)"), {"key": LEADER_LOCK_KEY}
            )
            connection.commit()
            yield connection if acquired else None
        finally:
            # Closes the database session itself: returned to the pool, it would keep the lock.
            connection.invalidate()


def attempt(
    project: ProjectRef, state: ProjectState, resources: Resources, sandboxes: SandboxProvider
) -> tuple[bool, str | None]:
    """Whether the state's target is reached, and why not when the attempt failed."""
    try:
        if TARGET[state] == "deleted":
            # Sandboxes first: they live outside the project's namespace and outlast it.
            sandboxes.ensure_sandboxes(project)
            return resources.remove(project), None
        # Its own resources first: a sandbox service outage then holds up only the sandboxes, and
        # a project whose namespace is taken gets none.
        running = resources.ensure(project)
        sandboxes.ensure_sandboxes(project)
    except ControlPlaneError as exc:
        return False, exc.detail
    except Exception:
        log.exception("project_sync_crashed", log_id="1da8fd", project_id=str(project.id))
        return False, UNEXPECTED_ERROR
    return running, None


def save(
    connection: Connection, project: ProjectRow, state: ProjectState, reason: str | None
) -> bool:
    """False when a user changed the state meanwhile: the result answers an older request."""
    result = connection.execute(
        update(ProjectRecord)
        .where(ProjectRecord.id == project.id, ProjectRecord.state == project.state)
        .values(state=state, state_reason=reason)
    )
    connection.commit()
    return result.rowcount == 1


def retry_delay(failures: int) -> float:
    return min(FIRST_RETRY_SECONDS * 2 ** (failures - 1), MAX_RETRY_SECONDS)


class Reconciler:
    """Keeps every project's resources in line with its state, in a background thread.

    The schedule lives in memory: after a restart every project is simply checked once.
    """

    def __init__(
        self,
        engine: Engine,
        resources: Resources,
        sandboxes: SandboxProvider,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._engine = engine
        self._resources = resources
        self._sandboxes = sandboxes
        self._clock = clock
        self._checks: dict[UUID, Check] = {}
        self._failing: str | None = None
        self._stopping = threading.Event()
        self._thread = threading.Thread(target=self._run, name="reconciler", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stopping.set()
        self._thread.join(timeout=STOP_TIMEOUT_SECONDS)

    def run_pass(self, connection: Connection) -> None:
        """Attempts every due project once.

        Runs on the connection holding the leader lock, so a lost lock fails the pass.
        """
        projects = connection.execute(
            select(
                ProjectRecord.id,
                ProjectRecord.slug,
                ProjectRecord.harness_version,
                ProjectRecord.max_sandboxes,
                ProjectRecord.requirements_draft_timeout_minutes,
                ProjectRecord.state,
                ProjectRecord.state_reason,
            ).order_by(ProjectRecord.created_at)
        ).all()
        agents = published_agents(connection)
        refs = {
            p.id: ProjectRef(
                id=p.id,
                slug=p.slug,
                harness_version=p.harness_version,
                agents=agents.get(p.id, ()),
                permission_policies=POLICIES,
                settings=ProjectSettings(
                    requirements_draft_timeout_minutes=p.requirements_draft_timeout_minutes
                ),
                sandbox_count=p.max_sandboxes if TARGET[p.state] == "active" else 0,
            )
            for p in projects
        }
        # No transaction stays open while attempts run, so requests never wait on the reconciler.
        connection.commit()
        self._checks = {p.id: self._checks[p.id] for p in projects if p.id in self._checks}
        due = [p for p in projects if self._is_due(p, refs[p.id])]
        transitions = [p for p in due if p.state != TARGET[p.state]]
        settled = [p for p in due if p.state == TARGET[p.state]]
        # Never-checked and changed projects first, then the longest overdue, so none waits
        # behind the others.
        settled.sort(key=lambda p: self._recheck_order(p, refs[p.id]))
        rechecks = settled[:MAX_RECHECKS_PER_PASS]
        for project in transitions + rechecks:
            if self._stopping.is_set():
                return
            self._reconcile(connection, project, refs[project.id])

    def _recheck_order(self, project: ProjectRow, ref: ProjectRef) -> float:
        check = self._checks.get(project.id)
        if check is None or check.ref != ref:
            return -math.inf
        return check.due_at

    def _is_due(self, project: ProjectRow, ref: ProjectRef) -> bool:
        check = self._checks.get(project.id)
        return (
            check is None
            or check.state != project.state
            or check.ref != ref
            or self._clock() >= check.due_at
        )

    def _reconcile(self, connection: Connection, project: ProjectRow, ref: ProjectRef) -> None:
        done, reason = attempt(ref, project.state, self._resources, self._sandboxes)
        state = TARGET[project.state] if done else project.state
        changed = (state, reason) != (project.state, project.state_reason)
        if changed and not save(connection, project, state, reason):
            self._checks.pop(project.id, None)
            return
        if reason:
            # Logged when the failure is new or its reason changes, not on every retry.
            if reason != project.state_reason:
                log.warning(
                    "project_sync_failed",
                    log_id="af90d6",
                    project_id=str(project.id),
                    reason=reason,
                )
            previous = self._checks.get(project.id)
            failures = previous.failures + 1 if previous and previous.state == state else 1
            self._checks[project.id] = Check(
                state, ref, self._clock() + retry_delay(failures), failures
            )
            return
        if done and (state != project.state or project.state_reason):
            log.info("project_synced", log_id="f70277", project_id=str(project.id), state=state)
        if done:
            self._checks[project.id] = Check(state, ref, self._clock() + RECHECK_SECONDS)
        else:
            # Still under way (a removal, or a runtime starting): checked again on the next pass.
            self._checks.pop(project.id, None)

    def _run(self) -> None:
        while not self._stopping.is_set():
            try:
                self._lead()
            except Exception as exc:
                # The loop must outlive a database outage; logged once per kind of failure.
                if type(exc).__name__ != self._failing:
                    log.exception("reconciler_pass_failed", log_id="361e27")
                    self._failing = type(exc).__name__
            self._stopping.wait(POLL_SECONDS)

    def _lead(self) -> None:
        with lead(self._engine) as connection:
            if connection is None:
                return
            log.info("reconciler_leading", log_id="5b7cea")
            self._failing = None
            while not self._stopping.is_set():
                self.run_pass(connection)
                self._stopping.wait(POLL_SECONDS)
