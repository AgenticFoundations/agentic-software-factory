# model_client

Builds a PydanticAI model per role from config/asf.yaml (`build_model`). Endpoint and key come from env/.env. PydanticAI handles calls, tool-call validation and retries.

Gotcha: local-coder is a reasoning model. Thinking counts toward max_tokens, so small limits give empty answers.
