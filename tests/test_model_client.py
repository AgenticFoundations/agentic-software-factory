from typing import Any

import pytest
from asf_model_client import AppConfig, LLMConfig, build_model, load_config


def test_load_config_reads_env(tmp_path: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "c.yaml"
    path.write_text("roles: {default: m}\n")
    monkeypatch.delenv("ASF_LLM_BASE_URL", raising=False)
    monkeypatch.delenv("ASF_LLM_API_KEY", raising=False)
    with pytest.raises(ValueError):
        load_config(path, env_file=None)
    monkeypatch.setenv("ASF_LLM_BASE_URL", "http://x/v1")
    monkeypatch.setenv("ASF_LLM_API_KEY", "secret")
    cfg = load_config(path, env_file=None)
    assert cfg.llm.base_url == "http://x/v1" and cfg.model_for("anything") == "m"


def test_build_model_uses_role_alias() -> None:
    llm = LLMConfig(base_url="http://x/v1", api_key="k", _env_file=None)  # type: ignore[call-arg]
    config = AppConfig(llm=llm, roles={"default": "model-a", "coder": "model-b"})
    assert build_model(config).model_name == "model-a"
    assert build_model(config, "coder").model_name == "model-b"
    assert build_model(config, "unknown").model_name == "model-a"
