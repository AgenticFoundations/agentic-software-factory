from pathlib import Path

import pytest
from asf_model_client import AppConfig, LLMGatewaySettings, build_model, load_config


@pytest.fixture
def gateway_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ASF_LLM_BASE_URL", "http://x/v1")
    monkeypatch.setenv("ASF_LLM_API_KEY", "secret")


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "c.yaml"
    path.write_text(text)
    return path


def test_load_config_requires_gateway_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ASF_LLM_BASE_URL", raising=False)
    monkeypatch.delenv("ASF_LLM_API_KEY", raising=False)
    with pytest.raises(ValueError):
        load_config(write(tmp_path, "role_models: {default: m}\n"))


@pytest.mark.usefixtures("gateway_env")
def test_load_config_reads_env_and_defaults(tmp_path: Path) -> None:
    config = load_config(write(tmp_path, "role_models: {default: m}\n"))
    assert config.llm.base_url == "http://x/v1"
    assert config.limits.max_retries == 1
    assert "secret" not in repr(config)  # key is a SecretStr


@pytest.mark.usefixtures("gateway_env")
@pytest.mark.parametrize(
    "text",
    [
        "role_models: {coder: m}\n",  # no default role
        "",  # empty file
        "llm: {api_key: committed}\nroles: {default: m}\n",  # secrets in YAML
        "limits: {timeout: 5}\nroles: {default: m}\n",  # typo in limits
    ],
)
def test_load_config_rejects_bad_yaml(tmp_path: Path, text: str) -> None:
    with pytest.raises(ValueError):
        load_config(write(tmp_path, text))


def test_build_model_uses_role_alias() -> None:
    llm = LLMGatewaySettings(base_url="http://x/v1", api_key="k")  # type: ignore[arg-type]
    config = AppConfig(llm=llm, role_models={"default": "model-a", "coder": "model-b"})
    assert build_model(config).model_name == "model-a"
    assert build_model(config, "coder").model_name == "model-b"
    assert build_model(config, "unknown").model_name == "model-a"
