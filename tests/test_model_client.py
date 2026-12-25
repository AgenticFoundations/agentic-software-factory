import secrets
from collections.abc import Callable
from pathlib import Path

import pytest
from asf_model_client import build_model, load_config
from asf_model_client.config import AppConfig, CallLimits, LLMGatewaySettings
from pydantic import SecretStr, ValidationError

GATEWAY_URL = "http://gateway.invalid/v1"
API_KEY = secrets.token_hex()
VALID_YAML = "role_models: {default: m}\n"


@pytest.fixture
def gateway_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ASF_LLM_BASE_URL", GATEWAY_URL)
    monkeypatch.setenv("ASF_LLM_API_KEY", API_KEY)


@pytest.fixture
def config_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Callable[[str], None]:
    def write(text: str) -> None:
        path = tmp_path / "asf.yaml"
        path.write_text(text)
        monkeypatch.setenv("ASF_CONFIG_PATH", str(path))

    return write


def test_load_config_requires_gateway_env(
    config_file: Callable[[str], None], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("ASF_LLM_BASE_URL", raising=False)
    monkeypatch.delenv("ASF_LLM_API_KEY", raising=False)
    with pytest.raises(ValueError):
        config_file(VALID_YAML)
        load_config()


@pytest.mark.usefixtures("gateway_env")
def test_load_config_reads_env_and_defaults(config_file: Callable[[str], None]) -> None:
    config_file(VALID_YAML)
    config = load_config()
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
            "limits: {timeout: 5}\nrole_models: {default: m}\n",
            ValidationError,
            "timeout",
            id="typo-in-limits",
        ),
    ],
)
def test_load_config_rejects_bad_yaml(
    config_file: Callable[[str], None], text: str, error: type[Exception], match: str
) -> None:
    with pytest.raises(error, match=match):
        config_file(text)
        load_config()


@pytest.mark.usefixtures("gateway_env")
def test_a_gateway_key_in_the_file_is_refused_without_echoing_it(
    config_file: Callable[[str], None],
) -> None:
    config_file("llm: {api_key: committed}\nrole_models: {default: m}\n")
    with pytest.raises(ValidationError, match="llm") as caught:
        load_config()
    assert "committed" not in str(caught.value)


def test_build_model_uses_role_alias() -> None:
    llm = LLMGatewaySettings(base_url=GATEWAY_URL, api_key=SecretStr(API_KEY))
    config = AppConfig(llm=llm, role_models={"default": "model-a", "coder": "model-b"})
    assert build_model(config).model_name == "model-a"
    assert build_model(config, "coder").model_name == "model-b"
    assert build_model(config, "unknown").model_name == "model-a"


def test_a_context_window_set_in_the_file_reaches_the_model() -> None:
    llm = LLMGatewaySettings(base_url=GATEWAY_URL, api_key=SecretStr(API_KEY))
    config = AppConfig(
        llm=llm, role_models={"default": "model-a"}, limits=CallLimits(context_window=32_000)
    )
    assert build_model(config).profile.get("context_window") == 32_000
