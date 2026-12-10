import threading
from collections.abc import Callable
from datetime import timedelta

import structlog
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from asf_control_plane.errors import ControlPlaneError
from asf_control_plane.projects.entities import ProjectRecord
from asf_control_plane.resources.interface import ProjectRef, Resources

log = structlog.stdlib.get_logger(__name__)

# Seconds to wait when nothing is due: the longest a change waits before work on it starts.
POLL_SECONDS = 10
# Longer than the slowest attempt; after it, a project claimed by a reconciler that died is due.
CLAIM = timedelta(minutes=2)
# Failed attempts back off exponentially between these: fast recovery from a brief outage, little
# load while something stays broken. Attempts never stop, so a fix elsewhere heals it unaided.
FIRST_RETRY_DELAY = timedelta(seconds=30)
MAX_RETRY_DELAY = timedelta(minutes=15)
# Settled projects are checked again this often, so resources changed by hand are put back.
RECHECK_INTERVAL = timedelta(minutes=5)
REMOVAL_CHECK_INTERVAL = timedelta(seconds=POLL_SECONDS)
STOP_TIMEOUT_SECONDS = 15
UNEXPECTED_ERROR = "An unexpected error occurred."
# Where each state is heading once its resources are in line.
TARGET = {
    "creating": "active",
    "starting": "active",
    "active": "active",
    "stopping": "stopped",
    "stopped": "stopped",
    "deleting": "deleted",
    "deleted": "deleted",
}


def sync_next(session: Session, get_resources: Callable[[], Resources]) -> bool:
    """Brings the next due project's resources in line with its state; False when none is due."""
    project = session.scalars(
        select(ProjectRecord)
        .where(ProjectRecord.next_sync_at <= func.now())
        .order_by(ProjectRecord.next_sync_at)
        .limit(1)
        # Reconcilers running side by side never take the same project.
        .with_for_update(skip_locked=True)
    ).first()
    if project is None:
        return False
    ref, started_in = ProjectRef(id=project.id, slug=project.slug), project.state
    # Claimed and committed before the slow work, so requests for this project never wait on the
    # row lock while the attempt talks to the resources.
    project.next_sync_at = func.now() + CLAIM
    session.commit()
    done, reason = attempt(ref, started_in, get_resources)
    project = session.get(ProjectRecord, ref.id, with_for_update=True, populate_existing=True)
    if project is not None and project.state == started_in:
        if reason is not None:
            record_failure(project, reason)
        elif done:
            record_success(project)
        else:
            project.next_sync_at = func.now() + REMOVAL_CHECK_INTERVAL
    # Otherwise a user changed the state meanwhile and this result answers an older request; the
    # change made the project due again.
    session.commit()
    return True


def attempt(
    project: ProjectRef, state: str, get_resources: Callable[[], Resources]
) -> tuple[bool, str | None]:
    """Whether the state's target is reached, and why not when the attempt failed."""
    try:
        resources = get_resources()
        if TARGET[state] == "deleted":
            return resources.remove(project), None
        resources.ensure(project)
    except ControlPlaneError as exc:
        return False, exc.detail
    except Exception:
        log.exception("project_sync_crashed", log_id="1da8fd", project_id=str(project.id))
        return False, UNEXPECTED_ERROR
    return True, None


def record_success(project: ProjectRecord) -> None:
    target = TARGET[project.state]
    # Logged when something changes, not on every recheck.
    if project.state != target or project.state_reason is not None:
        log.info("project_synced", log_id="f70277", project_id=str(project.id), state=target)
    project.state = target
    project.state_reason = None
    project.sync_attempts = 0
    # A deleted project's resources stay gone, so it needs no more checks.
    project.next_sync_at = None if target == "deleted" else func.now() + RECHECK_INTERVAL


def retry_delay(attempts: int) -> timedelta:
    # Capped at 2**10, well past the longest delay, because timedelta overflows on huge factors.
    return min(FIRST_RETRY_DELAY * 2 ** min(attempts - 1, 10), MAX_RETRY_DELAY)


def record_failure(project: ProjectRecord, reason: str) -> None:
    # Logged when the failure is new or its reason changes, not on every retry.
    if project.state_reason != reason:
        log.warning(
            "project_sync_failed", log_id="af90d6", project_id=str(project.id), reason=reason
        )
    project.state_reason = reason
    project.sync_attempts += 1
    project.next_sync_at = func.now() + retry_delay(project.sync_attempts)


class Reconciler:
    """Keeps every project's resources in line with its state, in a background thread."""

    def __init__(self, engine: Engine, get_resources: Callable[[], Resources]) -> None:
        self._engine = engine
        self._get_resources = get_resources
        self._stopping = threading.Event()
        self._thread = threading.Thread(target=self._run, name="reconciler", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stopping.set()
        # An attempt still talking to the resources is abandoned; its claim runs out on its own.
        self._thread.join(timeout=STOP_TIMEOUT_SECONDS)

    def _run(self) -> None:
        failing: str | None = None
        while not self._stopping.is_set():
            try:
                with Session(self._engine) as session:
                    busy = sync_next(session, self._get_resources)
            except Exception as exc:
                # The loop must outlive a database outage; logged once per kind of failure.
                if type(exc).__name__ != failing:
                    log.exception("reconciler_pass_failed", log_id="361e27")
                    failing = type(exc).__name__
                busy = False
            else:
                if failing is not None:
                    log.info("reconciler_recovered", log_id="93f069")
                    failing = None
            if not busy:
                self._stopping.wait(POLL_SECONDS)
