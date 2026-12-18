from asf_http.api import RequestModel
from pydantic import BaseModel, Field


class PingRequest(RequestModel):
    """A single test prompt for a role's model."""

    role: str = Field(
        default="default",
        description="Role whose model answers; unknown roles use `default`.",
        examples=["default"],
    )
    prompt: str = Field(
        default="Reply with exactly one word: pong",
        max_length=4000,  # a test prompt; bounds what this endpoint can spend
        description="Text sent to the model.",
        examples=["Reply with exactly one word: pong"],
    )
    max_tokens: int = Field(
        default=1024,
        gt=0,
        le=32768,  # sanity cap on what one test call can cost
        description="Generation limit. Reasoning models spend tokens thinking, so small "
        "values may leave none for the answer.",
        examples=[1024],
    )


class PingResponse(BaseModel):
    """The model's answer and the tokens it used."""

    output: str = Field(description="The model's answer.", examples=["pong"])
    model_alias: str = Field(
        description="Gateway alias of the model that answered.", examples=["local-coder"]
    )
    finish_reason: str | None = Field(
        description="Why the model stopped: `stop` finished, `length` cut off; other provider "
        "values may appear. `null` if not reported.",
        examples=["stop"],
    )
    input_tokens: int = Field(
        description="Input tokens the model counted, instructions included.", examples=[17]
    )
    output_tokens: int = Field(
        description="Tokens generated, including any thinking.", examples=[22]
    )
