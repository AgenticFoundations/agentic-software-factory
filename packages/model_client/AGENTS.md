# model_client

Builds a PydanticAI model per role (`build_model`). Roles and call limits come from the YAML file at `ASF_CONFIG_PATH` (`load_config`); gateway URL and key come only from `ASF_LLM_*` env vars. The package reads only the environment, never `.env`.

- Errors: `translate_model_errors` turns PydanticAI and gateway failures into this package's `ServiceError` subclasses, one per thing a caller can do about it; apps map those to HTTP statuses, chat messages or retries.

- Retries: HTTP retries/timeouts are the openai SDK's (`limits` in YAML). PydanticAI's Agent validates output and tool calls and re-asks the model.
- Reasoning models count thinking toward `max_tokens`; small limits can use it up before any answer.
