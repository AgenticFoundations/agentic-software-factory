# model_client

Builds a PydanticAI model per role (`build_model`). Roles and call limits come from YAML (`load_config`); gateway URL and key come only from `ASF_LLM_*` env vars. The package never reads `.env` unless the caller passes `env_file`.

- Retries: HTTP retries/timeouts are the openai SDK's (`limits` in YAML). PydanticAI's Agent validates output and tool calls and re-asks the model.
- The gateway key is control-plane only. Runtimes will point `base_url` at the control plane with their own token.
- Reasoning models count thinking toward `max_tokens`; small limits can use it up before any answer.
