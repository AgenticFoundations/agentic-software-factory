"""The control plane's configuration: environment variables only, each read once at startup."""

import asf_http.logs
from pydantic import Field, HttpUrl, IPvAnyNetwork, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEVELOPMENT_ONLY = "ASF_RUNTIME_URL is for development, outside the cluster, only."


class LogSettings(asf_http.logs.LogSettings):
    # The sandbox SDK logs upstream error bodies at warning level; failures are logged by kind
    # instead.
    levels: dict[str, asf_http.logs.LogLevel] = Field(
        default_factory=lambda: {"opensandbox": "ERROR"}
    )


class HostSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ASF_")

    # Unless a gateway in front already refuses unknown Host headers, only local hosts are served,
    # which blocks DNS-rebinding attacks from web pages.
    gateway_validates_host: bool = False


class DatabaseSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ASF_DATABASE_")

    url: SecretStr


class ClusterSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ASF_")

    # A kubeconfig context outside the cluster; unset inside it, where the pod's service account
    # is used.
    kube_context: str | None = None
    # Development: the one runtime on the host that every project's requests go to. Unset, each
    # project's own runtime is reached in the cluster.
    runtime_url: str | None = None

    @model_validator(mode="after")
    def runtime_url_only_outside_the_cluster(self) -> "ClusterSettings":
        # In a deployment it would serve every project from one runtime, mixing their data.
        if self.runtime_url and not self.kube_context:
            raise ValueError(DEVELOPMENT_ONLY)
        return self


class HarnessSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ASF_HARNESS_")

    version: str = Field(default="0.1.0", pattern=r"^\d+\.\d+\.\d+$", max_length=40)


class SandboxServiceSettings(BaseSettings):
    """The sandbox service (OpenSandbox): its lifecycle API, and what sandboxes run."""

    # No input in errors: a missing field would otherwise print the key next to it.
    model_config = SettingsConfigDict(env_prefix="ASF_SANDBOX_", hide_input_in_errors=True)

    api_url: HttpUrl
    api_key: SecretStr
    # The Host header to send when the API sits behind an ingress that routes by host name and is
    # reached by another address (development).
    api_host: str | None = None
    image: str = "python:3.12-slim"
    cpu: str = "500m"
    memory: str = "1Gi"


class RuntimeGatewaySettings(BaseSettings):
    """The LLM gateway as project runtimes reach it, which can differ from the control plane's."""

    # No input in errors: a missing field would otherwise print the key next to it.
    model_config = SettingsConfigDict(env_prefix="ASF_RUNTIME_LLM_", hide_input_in_errors=True)

    base_url: HttpUrl
    # Network policies match addresses, not host names, so the gateway's are stated.
    cidr: IPvAnyNetwork
    # The control plane's own key: every runtime shares it until projects get keys of their own.
    api_key: SecretStr = Field(validation_alias="ASF_LLM_API_KEY")


class RuntimeSandboxSettings(BaseSettings):
    """The sandbox service as project runtimes reach it, which can differ from the control plane."""

    # No input in errors: a missing field would otherwise print the key next to it.
    model_config = SettingsConfigDict(env_prefix="ASF_RUNTIME_SANDBOX_", hide_input_in_errors=True)

    api_url: HttpUrl
    # The control plane's own key: every runtime shares it until projects get keys of their own.
    api_key: SecretStr = Field(validation_alias="ASF_SANDBOX_API_KEY")
