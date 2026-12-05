from pydantic import BaseModel, Field

from asf_control_plane.schemas.common import example


class PingRequest(BaseModel):
    """A single test prompt for a role's model."""

    model_config = example({"role": "default", "max_tokens": 1024})

    role: str = Field(
        default="default",
        description="Role whose model answers; unknown roles use `default`.",
    )
    prompt: str = Field(
        default="Reply with exactly one word: pong",
        max_length=4000,
        description="Text sent to the model.",
    )
    max_tokens: int = Field(
        default=1024,
        gt=0,
        le=32768,
        description="Generation limit. Reasoning models spend tokens thinking, so small "
        "values may leave none for the answer.",
    )


class PingResponse(BaseModel):
    """The model's answer and the tokens it used."""

    model_config = example(
        {
            "output": "pong",
            "model_alias": "local-coder",
            "finish_reason": "stop",
            "input_tokens": 17,
            "output_tokens": 22,
        }
    )

    output: str = Field(description="The model's answer.")
    model_alias: str = Field(description="Gateway alias of the model that answered.")
    finish_reason: str | None = Field(description="`stop`: finished. `length`: cut off.")
    input_tokens: int = Field(description="Tokens in the prompt.")
    output_tokens: int = Field(description="Tokens generated, including any thinking.")
