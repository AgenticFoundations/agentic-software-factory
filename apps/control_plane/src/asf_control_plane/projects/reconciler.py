import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import structlog
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from asf_control_plane.errors import ControlPlaneError
from asf_control_plane.projects.entities import ProjectRecord
from asf_control_plane.resources.interface import ProjectRef, Resources

log = structlog.stdlib.get_logger(__name__)

# Seconds to wait when nothing is due: the longest a change waits before its resources follow.
POLL_SECONDS = 10
# Failed attempts back off exponentially between these: fast recovery from a brief outage, little
# load while something stays broken. Attempts never stop, so a fix elsewhere heals it unaided.
FIRST_RETRY = timedelta(seconds=30)
LONGEST_RETRY = timedelta(minutes=15)
# Synced projects are checked again this often, so resources changed by hand are put back.
RECHECK_AFTER = timedelta(minutes=5)
UNEXPECTED_ERROR = "Unexpected error; it is retried automatically."


def sync_next(session: Session, resources: Resources) -> bool:
    """Brings the next due project's resources in line with its status; False when none is due."""
    now = datetime.now(UTC)
    project = session.scalars(
        select(ProjectRecord)
        .where(ProjectRecord.next_sync_at <= now)
        .order_by(ProjectRecord.next_sync_at)
        .limit(1)
        # Reconcilers running side by side never take the same project.
        .with_for_update(skip_locked=True)
    ).first()
    if project is None:
        return False
    ref = ProjectRef(id=project.id, slug=project.slug)
    try:
        if project.status == "deleted":
            resources.remove(ref)
        else:
            resources.ensure(ref)
    except ControlPlaneError as exc:
        record_failure(project, exc.detail)
    except Exception:
        log.exception("project_sync_crashed", log_id="1da8fd", project_id=str(project.id))
        record_failure(project, UNEXPECTED_ERROR)
    else:
        # Logged when the state changes, not on every recheck.
        if project.sync_state != "synced":
            log.info("project_synced", log_id="f70277", project_id=str(project.id))
        project.sync_state = "synced"
        project.sync_error = None
        project.sync_attempts = 0
        project.synced_at = now
        # A deleted project's resources stay gone, so it needs no more checks.
        project.next_sync_at = None if project.status == "deleted" else now + RECHECK_AFTER
    session.commit()
    return True


def retry_delay(attempts: int) -> timedelta:
    # The exponent stops growing once past the longest wait, so it can never overflow.
    return min(FIRST_RETRY * 2 ** min(attempts - 1, 10), LONGEST_RETRY)


def record_failure(project: ProjectRecord, reason: str) -> None:
    # Logged when the failure is new or its reason changes, not on every retry.
    if project.sync_state != "failed" or project.sync_error != reason:
        log.warning(
            "project_sync_failed", log_id="af90d6", project_id=str(project.id), reason=reason
        )
    project.sync_state = "failed"
    project.sync_error = reason
    project.sync_attempts += 1
    project.next_sync_at = datetime.now(UTC) + retry_delay(project.sync_attempts)


class Reconciler:
    """Keeps every project's resources in line with its status, in a background thread."""

    def __init__(self, engine: Engine, get_resources: Callable[[], Resources]) -> None:
        self._engine = engine
        self._get_resources = get_resources
        self._stopping = threading.Event()
        self._thread = threading.Thread(target=self._run, name="reconciler", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stopping.set()
        self._thread.join()

    def _run(self) -> None:
        while not self._stopping.is_set():
            try:
                with Session(self._engine) as session:
                    busy = sync_next(session, self._get_resources())
            except Exception:
                # The loop must outlive a database or cluster outage; it tries again shortly.
                log.exception("reconciler_pass_failed", log_id="361e27")
                busy = False
            if not busy:
                self._stopping.wait(POLL_SECONDS)
