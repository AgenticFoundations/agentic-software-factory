from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from asf_project_runtime.agents import service
from asf_project_runtime.agents.service import Model, get_model
from asf_project_runtime.api import schemas

router = APIRouter()


@router.post(
    "/ask-model",
    summary="Ask the model a question",
    description="Sends one prompt to the project's default model and returns its answer. "
    "Temporary, for testing model access until agents can chat.",
    responses={
        200: {"description": "The model answered."},
        404: {"description": "The project has no agent with this `agent_id`."},
        502: {
            "description": "The gateway rejected the request (bad key, unknown model), or the "
            "model gave no usable answer (e.g. `max_tokens` used up)."
        },
        503: {"description": "Model unreachable, overloaded or rate-limited; retry later."},
    },
)
async def ask_model(
    body: schemas.AskRequest, model: Annotated[Model, Depends(get_model)]
) -> schemas.AskResponse:
    system_prompt: list[str] = []
    if body.agent_id is not None:
        agent = next((a for a in service.read_agents() if a.id == body.agent_id), None)
        if agent is None:
            raise HTTPException(404, "The project has no agent with this id.")
        system_prompt.append(agent.system_prompt)
    try:
        output = await service.run_prompt(
            model,
            body.prompt,
            system_prompt=system_prompt,
            max_tokens=body.max_tokens,
        )
    except (service.ModelMaxTokensUsedUpError, service.ModelNoAnswerError) as exc:
        raise HTTPException(502, str(exc)) from exc
    except service.ModelGatewayRejectedError as exc:
        raise HTTPException(502, str(exc)) from exc
    except service.ModelUnreachableError as exc:
        raise HTTPException(503, str(exc)) from exc
    return schemas.AskResponse(output=output, model_alias=model.model_name)
