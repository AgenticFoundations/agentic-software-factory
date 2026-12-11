# model_client

Builds a PydanticAI model per role (`build_model`). Roles and call limits come from YAML (`load_config`); gateway URL and key come only from `ASF_LLM_*` env vars. The package reads only the environment, never `.env`; callers load `.env` themselves if they want it.

- Retries: HTTP retries/timeouts are the openai SDK's (`limits` in YAML). PydanticAI's Agent validates output and tool calls and re-asks the model.
- Reasoning models count thinking toward `max_tokens`; small limits can use it up before any answer.
