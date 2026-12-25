from collections.abc import Collection, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, override

import anyio.to_thread
from alembic import command
from alembic.config import Config
from asf_pagination.keyset import paginate
from sqlalchemy import (
    JSON,
    DateTime,
    Dialect,
    Engine,
    Select,
    String,
    TypeDecorator,
    create_engine,
    select,
)
from sqlalchemy import update as sql_update
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column
from sqlalchemy.pool import NullPool

from asf_project_runtime.workgraph.base import Event, EventStatus, NewEvent

MIGRATIONS = Path(__file__).parent / "migrations"


class UtcDateTime(TypeDecorator[datetime]):
    """SQLite keeps no time zone: times are stored in UTC and read back as UTC."""

    impl = DateTime
    cache_ok = True

    @override
    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        return None if value is None else value.astimezone(UTC).replace(tzinfo=None)

    @override
    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        return None if value is None else value.replace(tzinfo=UTC)


class Base(DeclarativeBase):
    pass


class EventRecord(Base):
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(primary_key=True)
    type: Mapped[str] = mapped_column(String(100), index=True)
    status: Mapped[EventStatus] = mapped_column(index=True)
    emitted_by: Mapped[str] = mapped_column(String(100))
    handler: Mapped[str | None] = mapped_column(String(100))
    priority: Mapped[int | None]
    task: Mapped[str | None] = mapped_column(String(100))
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)
    not_before: Mapped[datetime | None] = mapped_column(UtcDateTime)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime)

    def to_event(self) -> Event:
        return Event(
            id=self.id,
            type=self.type,
            status=self.status,
            emitted_by=self.emitted_by,
            handler=self.handler,
            priority=self.priority,
            task=self.task,
            payload=self.payload,
            not_before=self.not_before,
            created_at=self.created_at,
        )


def migrate(engine: Engine) -> None:
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")


class SqliteWorkGraph:
    """The work graph in a SQLite file, brought up to date when opened.

    Calls run in a worker thread, so the event loop never waits on the disk.
    """

    def __init__(self, path: Path) -> None:
        # A connection per call: SQLite opens one in microseconds, and none stays open after it.
        self._engine = create_engine(f"sqlite:///{path}", poolclass=NullPool)
        migrate(self._engine)

    async def append(
        self, events: Sequence[NewEvent], *, handled: int | None = None
    ) -> list[Event]:
        return await anyio.to_thread.run_sync(self._append, events, handled)

    async def start(self, event_id: int) -> None:
        await anyio.to_thread.run_sync(self._start, event_id)

    async def requeue(self, event_id: int, not_before: datetime | None) -> None:
        await anyio.to_thread.run_sync(self._requeue, event_id, not_before)

    async def find(
        self, *, status: EventStatus | None = None, types: Collection[str] | None = None
    ) -> list[Event]:
        return await anyio.to_thread.run_sync(self._find, status, types)

    async def page(self, limit: int, cursor: str | None) -> tuple[list[Event], str | None]:
        return await anyio.to_thread.run_sync(self._page, limit, cursor)

    def _append(self, events: Sequence[NewEvent], handled: int | None) -> list[Event]:
        now = datetime.now(UTC)
        records = [
            EventRecord(
                type=event.type,
                status="queued" if event.handler else "done",
                emitted_by=event.emitted_by,
                handler=event.handler,
                priority=event.priority,
                task=event.task,
                payload=dict(event.payload),
                not_before=event.not_before,
                created_at=now,
            )
            for event in events
        ]
        with Session(self._engine) as session, session.begin():
            session.add_all(records)
            if handled is not None:
                session.execute(
                    sql_update(EventRecord).where(EventRecord.id == handled).values(status="done")
                )
            session.flush()
            return [record.to_event() for record in records]

    def _start(self, event_id: int) -> None:
        with Session(self._engine) as session, session.begin():
            session.execute(
                sql_update(EventRecord).where(EventRecord.id == event_id).values(status="running")
            )

    def _requeue(self, event_id: int, not_before: datetime | None) -> None:
        with Session(self._engine) as session, session.begin():
            session.execute(
                sql_update(EventRecord)
                .where(EventRecord.id == event_id, EventRecord.status == "running")
                .values(status="queued", not_before=not_before)
            )

    def _find(self, status: EventStatus | None, types: Collection[str] | None) -> list[Event]:
        query = select(EventRecord).order_by(EventRecord.id)
        if status is not None:
            query = query.where(EventRecord.status == status)
        if types is not None:
            query = query.where(EventRecord.type.in_(types))
        with Session(self._engine) as session:
            return [record.to_event() for record in session.scalars(query)]

    def _page(self, limit: int, cursor: str | None) -> tuple[list[Event], str | None]:
        query: Select[Any] = select(EventRecord).order_by(EventRecord.id.desc())
        with Session(self._engine) as session:
            records, next_cursor = paginate(session, query, limit, cursor)
            return [record.to_event() for record in records], next_cursor
