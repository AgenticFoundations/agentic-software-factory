from collections.abc import Awaitable, Callable
from pathlib import Path, PurePosixPath

from fastapi import Request
from fastapi_problem_details import ProblemResponse
from starlette.exceptions import HTTPException
from starlette.responses import Response
from starlette.staticfiles import StaticFiles

WEB_DIST = Path("apps/web/dist")

NotFoundHandler = Callable[[Request, Exception], Awaitable[Response]]


def web_ui() -> NotFoundHandler | None:
    if not (WEB_DIST / "index.html").is_file():
        return None
    files = StaticFiles(directory=WEB_DIST)

    async def serve(request: Request, _exc: Exception) -> Response:
        path = PurePosixPath(files.get_path(request.scope))
        if request.method in {"GET", "HEAD"} and path.parts[:1] != ("api",):
            try:
                return await files.get_response(str(path), request.scope)
            except HTTPException:
                # A miss without a file extension is a client-side route; a missing file stays 404.
                if "." not in path.name:
                    return await files.get_response("index.html", request.scope)
        return ProblemResponse(404)

    return serve
