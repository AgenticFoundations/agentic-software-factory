from pathlib import Path

from starlette.exceptions import HTTPException
from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

WEB_DIR = Path("apps/web/dist")


class SinglePageApp(StaticFiles):
    async def get_response(self, path: str, scope: Scope) -> Response:
        try:
            return await super().get_response(path, scope)
        except HTTPException as exc:
            # Client-side routes have no file, so the app's index.html renders them.
            # Unknown API paths stay a 404 problem instead of returning HTML.
            if exc.status_code != 404 or path.split("/", 1)[0] == "api":
                raise
            return await super().get_response("index.html", scope)


def web_app() -> SinglePageApp | None:
    if not (WEB_DIR / "index.html").is_file():
        return None
    return SinglePageApp(directory=WEB_DIR, html=True)
