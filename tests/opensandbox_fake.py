import json
from typing import Any
from uuid import uuid4

import httpx
from asf_contracts.sandboxes import PROJECT_KEY

DONE = {"type": "execution_complete", "exit_code": 0}


class FakeOpenSandbox:
    """OpenSandbox's lifecycle API and command proxy, in memory, as its SDK calls them.

    Like the real service it lists newest first, and a deleted sandbox stays listed as `Stopping`
    until `settle()`.
    """

    def __init__(self) -> None:
        self.sandboxes: dict[str, dict[str, Any]] = {}
        self.created: list[dict[str, Any]] = []
        self.requests: list[httpx.Request] = []
        self.commands: list[dict[str, Any]] = []
        self.command_events: list[dict[str, Any]] = [DONE]
        self.command_status = 200
        self.status = 0
        self.ignore_filter = False
        self._clock = 0

    def add(self, metadata: dict[str, str], state: str = "Running") -> str:
        sandbox_id = str(uuid4())
        self._clock += 1
        self.sandboxes[sandbox_id] = {
            "id": sandbox_id,
            "status": {"state": state},
            "metadata": metadata,
            "image": {"uri": "python:3.12-slim"},
            "entrypoint": ["tail", "-f", "/dev/null"],
            "createdAt": f"2026-12-12T05:{self._clock // 60:02d}:{self._clock % 60:02d}Z",
        }
        return sandbox_id

    def add_for(self, project_id: object, state: str = "Running") -> str:
        return self.add({PROJECT_KEY: str(project_id), "asf-managed-by": "asf"}, state)

    def live(self) -> set[str]:
        return {i for i, s in self.sandboxes.items() if s["status"]["state"] != "Stopping"}

    def settle(self) -> None:
        self.sandboxes = {i: s for i, s in self.sandboxes.items() if i in self.live()}

    def _list(self, request: httpx.Request) -> httpx.Response:
        key, _, value = request.url.params["metadata"].partition("=")
        state = request.url.params.get("state")
        page = int(request.url.params.get("page", 1))
        size = int(request.url.params.get("pageSize", 100))
        matching = [
            s
            for s in self.sandboxes.values()
            if (self.ignore_filter or s["metadata"].get(key) == value)
            and state in (None, s["status"]["state"])
        ]
        matching.sort(key=lambda s: s["createdAt"], reverse=True)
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
        if parts[2:] == ["proxy", "44772", "ping"]:
            # execd answers the readiness ping; the SDK polls it until the sandbox is ready.
            return httpx.Response(200, json={"status": "ok"})
        if len(parts) == 4 and parts[2] == "endpoints":
            if parts[1] not in self.live():
                return httpx.Response(404, json={"code": "NOT_FOUND", "message": "gone"})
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
            sandbox = self.sandboxes.get(parts[1])
            if sandbox is None:
                return httpx.Response(404, json={"code": "NOT_FOUND", "message": "gone"})
            sandbox["status"]["state"] = "Stopping"
            return httpx.Response(204)
        return httpx.Response(404)
