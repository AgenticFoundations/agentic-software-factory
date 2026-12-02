from pydantic import BaseModel, Field


class PingRequest(BaseModel):
    role: str = Field(
        default="default",
        description="Role whose model should answer. Unknown roles fall back to `default`.",
        examples=["default"],
    )
    message: str = Field(
        default="Reply with exactly one word: pong",
        description="Message sent to the model.",
        examples=["Reply with exactly one word: pong"],
    )
    max_tokens: int = Field(
        default=1024,
        gt=0,
        description=(
            "Maximum tokens the model may generate. Reasoning models spend tokens thinking, "
            "so small values can produce empty answers."
        ),
        examples=[1024],
    )


class PingResponse(BaseModel):
    output: str = Field(description="The model's answer.", examples=["pong"])
    model: str = Field(description="Model alias that answered.", examples=["local-coder"])
    input_tokens: int = Field(description="Tokens sent to the model.", examples=[17])
    output_tokens: int = Field(
        description="Tokens generated, including any thinking.", examples=[22]
    )
