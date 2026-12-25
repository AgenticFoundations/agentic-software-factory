from pathlib import Path

import pytest
from asf_project_runtime.workgraph.base import NewEvent
from asf_project_runtime.workgraph.sqlite import SqliteWorkGraph
from conftest import project_runtime_app
from fastapi.testclient import TestClient


async def test_the_timeline_pages_through_every_event_newest_first_as_new_ones_arrive(
    tmp_path: Path,
) -> None:
    graph = SqliteWorkGraph(tmp_path / "events.sqlite")
    await graph.append([NewEvent(type=f"user.thing.{n}", emitted_by="user") for n in range(5)])
    with TestClient(project_runtime_app()) as client:
        pages = [client.get("/public/events", params={"limit": 2}).json()]
        await graph.append([NewEvent(type="user.thing.new", emitted_by="user")])
        while pages[-1]["next_cursor"] is not None:
            cursor = pages[-1]["next_cursor"]
            pages.append(client.get("/public/events", params={"limit": 2, "cursor": cursor}).json())
    assert [[e["type"] for e in page["items"]] for page in pages] == [
        ["user.thing.4", "user.thing.3"],
        ["user.thing.2", "user.thing.1"],
        ["user.thing.0"],
    ]


@pytest.mark.parametrize(
    "cursor",
    [
        pytest.param("not base64!", id="not-base64"),
        pytest.param("PGk6NDI=", id="backwards"),
        pytest.param("Png6MQ==", id="unknown-value-type"),
        pytest.param("Pmk6OTk5OTk5OTk5OTk5OTk5OTk5OTk5OTk=", id="too-large"),
    ],
)
def test_a_cursor_the_timeline_cant_use_is_refused(cursor: str) -> None:
    with TestClient(project_runtime_app()) as client:
        response = client.get("/public/events", params={"cursor": cursor})
    assert response.status_code == 400
