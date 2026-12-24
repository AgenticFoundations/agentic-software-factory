from fastapi import APIRouter

from asf_project_runtime.api import schemas
from asf_project_runtime.api.dependencies import WorkGraphDep
from asf_project_runtime.tools.questions import open_questions

router = APIRouter()


@router.get(
    "/questions",
    summary="List the open questions",
    description=(
        "The questions the product manager still has for the user, all at once and oldest first, "
        "each with what it decided for now. A question leaves the list once the product manager "
        "resolves it with the user's answer."
    ),
    responses={200: {"description": "The open questions."}},
)
async def list_questions(graph: WorkGraphDep) -> schemas.OpenQuestionList:
    return schemas.OpenQuestionList(
        items=[
            schemas.OpenQuestion.model_validate(question, from_attributes=True)
            for question in await open_questions(graph)
        ]
    )
