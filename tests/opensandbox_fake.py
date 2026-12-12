import json
from typing import Any
from uuid import uuid4

import httpx
from asf_contracts.sandboxes import PROJECT_KEY

DONE = {"type": "execution_complete", "exit_code": 0}


class FakeOpenSandbox:
    """OpenSandbox's lifecycle API and command proxy, in memory, as its SDK calls them."""

    def __init__(self) -> None:
        self.sandboxes: dict[str, dict[str, Any]] = {}
        self.created: list[dict[str, Any]] = []
        self.requests: list[httpx.Request] = []
        self.commands: list[dict[str, Any]] = []
        self.command_events: list[dict[str, Any]] = [DONE]
        self.command_status = 200
        self.status = 0

    def add(self, metadata: dict[str, str], state: str = "Running") -> str:
        sandbox_id = uuid4().hex
        self.sandboxes[sandbox_id] = {
            "id": sandbox_id,
            "status": {"state": state},
            "metadata": metadata,
            "image": {"uri": "python:3.12-slim"},
            "entrypoint": ["sleep", "infinity"],
            "createdAt": f"2026-12-12T05:00:{len(self.sandboxes):02d}Z",
        }
        return sandbox_id

    def add_for(self, project_id: object, state: str = "Running") -> str:
        return self.add({PROJECT_KEY: str(project_id), "asf-managed-by": "asf"}, state)

    def _list(self, request: httpx.Request) -> httpx.Response:
        key, _, value = request.url.params["metadata"].partition("=")
        state = request.url.params.get("state")
        page = int(request.url.params.get("page", 1))
        size = int(request.url.params.get("pageSize", 100))
        matching = [
            s
            for s in self.sandboxes.values()
            if s["metadata"].get(key) == value and state in (None, s["status"]["state"])
        ]
        items = matching[(page - 1) * size : page * size]
        pagination = {
            "page": page,
            "pageSize": size,
            "totalItems": len(matching),
            "totalPages": -(-len(matching) // size),
            "hasNextPage": page * size < len(matching),
        }
        return httpx.Response(200, json={"items": items, "pagination": pagination})

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.status:
            return httpx.Response(self.status, json={"code": "ERROR", "message": "failed"})
        parts = request.url.path.removeprefix("/v1/").strip("/").split("/")
        if parts[2:] == ["proxy", "44772", "command"]:
            self.commands.append(json.loads(request.content))
            # Like execd: one bare JSON object per event, each followed by a blank line.
            lines = "".join(json.dumps({"timestamp": 1, **e}) + "\n\n" for e in self.command_events)
            return httpx.Response(
                self.command_status,
                content=lines.encode(),
                headers={"content-type": "text/event-stream"},
            )
        if len(parts) == 4 and parts[2] == "endpoints":
            proxied = request.url.params.get("use_server_proxy") == "true"
            host = request.url.host if proxied else "sandbox.example.com"
            route = f"v1/sandboxes/{parts[1]}/proxy/{parts[3]}" if proxied else parts[1]
            return httpx.Response(200, json={"endpoint": f"{host}/{route}"})
        return self._lifecycle(request, parts)

    def _lifecycle(self, request: httpx.Request, parts: list[str]) -> httpx.Response:
        if parts == ["sandboxes"] and request.method == "GET":
            return self._list(request)
        if parts == ["sandboxes"] and request.method == "POST":
            body = json.loads(request.content)
            self.created.append(body)
            return httpx.Response(202, json=self.sandboxes[self.add(body["metadata"])])
        if len(parts) == 2 and request.method == "DELETE":
            return httpx.Response(204 if self.sandboxes.pop(parts[1], None) else 404)
        return httpx.Response(404)
