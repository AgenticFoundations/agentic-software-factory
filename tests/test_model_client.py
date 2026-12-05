from collections.abc import Callable
from pathlib import Path

import pytest
from asf_model_client import AppConfig, LLMGatewaySettings, build_model, load_config
from asf_model_client.config import UnknownConfigKeysError
from pydantic import SecretStr, ValidationError

GATEWAY_URL = "http://gateway.invalid/v1"
API_KEY = "test-key"  # pragma: allowlist secret (fake)
VALID_YAML = "role_models: {default: m}\n"


@pytest.fixture
def gateway_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ASF_LLM_BASE_URL", GATEWAY_URL)
    monkeypatch.setenv("ASF_LLM_API_KEY", API_KEY)


@pytest.fixture
def config_file(tmp_path: Path) -> Callable[[str], Path]:
    def write(text: str) -> Path:
        path = tmp_path / "asf.yaml"
        path.write_text(text)
        return path

    return write


def test_load_config_requires_gateway_env(
    config_file: Callable[[str], Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("ASF_LLM_BASE_URL", raising=False)
    monkeypatch.delenv("ASF_LLM_API_KEY", raising=False)
    with pytest.raises(ValueError):
        load_config(config_file(VALID_YAML))


@pytest.mark.usefixtures("gateway_env")
def test_load_config_reads_env_and_defaults(config_file: Callable[[str], Path]) -> None:
    config = load_config(config_file(VALID_YAML))
    assert config.llm.base_url == GATEWAY_URL
    assert config.limits.max_retries == 1
    assert API_KEY not in repr(config)


@pytest.mark.usefixtures("gateway_env")
@pytest.mark.parametrize(
    ("text", "error", "match"),
    [
        pytest.param("role_models: {coder: m}\n", ValidationError, "default", id="no-default-role"),
        pytest.param("", ValidationError, "role_models", id="empty-file"),
        pytest.param(
            "llm: {api_key: committed}\nrole_models: {default: m}\n",
            UnknownConfigKeysError,
            "llm",
            id="secrets-in-yaml",
        ),
        pytest.param(
            "limits: {timeout: 5}\nrole_models: {default: m}\n",
            ValidationError,
            "timeout",
            id="typo-in-limits",
        ),
    ],
)
def test_load_config_rejects_bad_yaml(
    config_file: Callable[[str], Path], text: str, error: type[Exception], match: str
) -> None:
    with pytest.raises(error, match=match):
        load_config(config_file(text))


def test_build_model_uses_role_alias() -> None:
    llm = LLMGatewaySettings(base_url=GATEWAY_URL, api_key=SecretStr(API_KEY))
    config = AppConfig(llm=llm, role_models={"default": "model-a", "coder": "model-b"})
    assert build_model(config).model_name == "model-a"
    assert build_model(config, "coder").model_name == "model-b"
    assert build_model(config, "unknown").model_name == "model-a"
