from fastapi import APIRouter, status

from asf_project_runtime.api.dependencies import SupervisorDep

router = APIRouter(tags=["work loop"])


@router.post(
    "/halt",
    summary="Halt the agents' work",
    description=(
        "Records a halt: the runs going are cancelled moments later and run again from their "
        "start on resume, and no new work starts until then, across restarts too. Halting a "
        "halted project changes nothing. Chats go on."
    ),
    status_code=status.HTTP_204_NO_CONTENT,
    responses={204: {"description": "The halt is recorded."}},
)
async def halt(supervisor: SupervisorDep) -> None:
    await supervisor.halt()


@router.post(
    "/resume",
    summary="Resume the agents' work",
    description=(
        "Lets the agents' work go on after a halt; a run the halt cut off starts again from its "
        "start. Resuming work that isn't halted changes nothing."
    ),
    status_code=status.HTTP_204_NO_CONTENT,
    responses={204: {"description": "The resume is recorded."}},
)
async def resume(supervisor: SupervisorDep) -> None:
    await supervisor.resume()
