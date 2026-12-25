from asf_pagination.errors import InvalidCursorError
from asf_pagination.params import PageParams
from fastapi import APIRouter
from fastapi.exceptions import RequestValidationError

from asf_project_runtime.api import schemas
from asf_project_runtime.api.dependencies import WorkGraphDep
from asf_project_runtime.api.responses import error_responses

router = APIRouter()


@router.get(
    "/events",
    summary="List the events",
    description=(
        "The project's timeline: everything its agents, the user and the work loop recorded, "
        "newest first and paged. Events are never changed or removed: a cursor always continues "
        "from the same event, and new ones appear only at the start of the first page."
    ),
    responses={
        200: {"description": "A page of events."},
        **error_responses(InvalidCursorError, RequestValidationError),
    },
)
async def list_events(page: PageParams, graph: WorkGraphDep) -> schemas.ProjectEventList:
    events, next_cursor = await graph.page(page.limit, page.cursor)
    return schemas.ProjectEventList(
        items=[schemas.ProjectEvent.model_validate(e, from_attributes=True) for e in events],
        next_cursor=next_cursor,
    )
