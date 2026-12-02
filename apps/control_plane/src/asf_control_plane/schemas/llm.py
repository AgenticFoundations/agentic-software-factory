from pydantic import BaseModel, Field


class PingRequest(BaseModel):
    """A single test message to send to a role's model."""

    role: str = Field(
        default="default",
        description="Role whose model should answer. Unknown roles fall back to `default`.",
        examples=["default"],
    )
    prompt: str = Field(
        default="Reply with exactly one word: pong",
        max_length=4000,
        description="Prompt sent to the model.",
        examples=["Reply with exactly one word: pong"],
    )
    max_tokens: int = Field(
        default=1024,
        gt=0,
        le=32768,
        description=(
            "Maximum tokens the model may generate. Reasoning models spend tokens thinking, "
            "so small values can use up the budget before any answer (returns 502)."
        ),
        examples=[1024],
    )


class PingResponse(BaseModel):
    """The model's answer and token usage."""

    output: str = Field(description="The model's answer.", examples=["pong"])
    model_alias: str = Field(description="Model alias used for the role.", examples=["local-coder"])
    finish_reason: str | None = Field(
        description="Why the model stopped. `length` means the answer was cut off.",
        examples=["stop"],
    )
    input_tokens: int = Field(description="Tokens sent to the model.", examples=[17])
    output_tokens: int = Field(
        description="Tokens generated, including any thinking.", examples=[22]
    )
