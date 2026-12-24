from fastapi import APIRouter, status

from asf_project_runtime.api.dependencies import SupervisorDep

router = APIRouter(tags=["work loop"])


@router.post(
    "/halt",
    summary="Stop the agents' work",
    description=(
        "Stops the run going, which runs again from its start on resume, and starts no new "
        "work until the project resumes. Chats go on."
    ),
    status_code=status.HTTP_204_NO_CONTENT,
    responses={204: {"description": "The agents' work stops."}},
)
async def halt(supervisor: SupervisorDep) -> None:
    await supervisor.halt()


@router.post(
    "/resume",
    summary="Resume the agents' work",
    description=(
        "Picks up the agents' work where it stopped. Resuming work that runs changes nothing."
    ),
    status_code=status.HTTP_204_NO_CONTENT,
    responses={204: {"description": "The agents' work resumes."}},
)
async def resume(supervisor: SupervisorDep) -> None:
    await supervisor.resume()
