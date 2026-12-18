import base64
import copy
import hashlib
import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, cast

import structlog
import yaml
from asf_contracts.agents import dump_agents
from asf_contracts.policies import dump_policies
from kubernetes import client, utils
from kubernetes import config as kube_config
from kubernetes.client.exceptions import ApiException
from pydantic import Field, HttpUrl, IPvAnyNetwork, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from urllib3.exceptions import HTTPError

from asf_control_plane.resources.errors import (
    ResourcesConflictError,
    ResourcesNotStartingError,
    ResourcesRejectedError,
    ResourcesUnavailableError,
)
from asf_control_plane.resources.interface import ProjectRef

log = structlog.stdlib.get_logger(__name__)

MANAGED_BY_LABEL = "app.kubernetes.io/managed-by"
PROJECT_ID_LABEL = "asf.dev/project-id"
CONFIG_HASH_ANNOTATION = "asf.dev/config-hash"
# Seconds per Kubernetes call; without it, a silent API server can hold a request thread
# indefinitely.
REQUEST_TIMEOUT = 10
FIELD_MANAGER = "asf-control-plane"
APPLY_PATCH = "application/apply-patch+yaml"

# Tagged with the project's harness version.
RUNTIME_IMAGE = "ghcr.io/agenticfoundations/asf-runtime"
RUNTIME_PORT = 8000
# The runtime reads each at the path its Deployment sets.
AGENTS_FILE = "agents.yaml"
PERMISSION_POLICIES_FILE = "policies.yaml"

MANIFEST_TEMPLATE = list(
    yaml.safe_load_all((Path(__file__).parent / "kubernetes.yaml").read_text())
)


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


def create_api_client() -> client.ApiClient:
    # A kubeconfig context outside the cluster; unset inside it, where the pod's service account
    # is used.
    context = os.environ.get("ASF_KUBE_CONTEXT")
    configuration = client.Configuration()
    if context:
        kube_config.load_kube_config(context=context, client_configuration=configuration)
    else:
        kube_config.load_incluster_config(client_configuration=configuration)
    # No silent retries (urllib3 would retry three times), so a call never outlasts its timeout.
    configuration.retries = False
    return client.ApiClient(configuration)


def namespace_name(slug: str) -> str:
    return f"asf-{slug}"


def b64(value: str) -> str:
    return base64.b64encode(value.encode()).decode()


def render_manifests(
    project: ProjectRef, gateway: RuntimeGatewaySettings, sandboxes: RuntimeSandboxSettings
) -> list[dict[str, Any]]:
    manifests = copy.deepcopy(MANIFEST_TEMPLATE)
    labels = {MANAGED_BY_LABEL: "asf", PROJECT_ID_LABEL: str(project.id)}
    gateway_data = {
        "ASF_LLM_BASE_URL": b64(str(gateway.base_url)),
        "ASF_LLM_API_KEY": b64(gateway.api_key.get_secret_value()),
    }
    sandbox_data = {
        "ASF_SANDBOX_API_URL": b64(str(sandboxes.api_url)),
        "ASF_SANDBOX_API_KEY": b64(sandboxes.api_key.get_secret_value()),
    }
    for manifest in manifests:
        manifest["metadata"].setdefault("labels", {}).update(labels)
        if manifest["kind"] == "Deployment":
            template = manifest["spec"]["template"]
            template["spec"]["containers"][0]["image"] = (
                f"{RUNTIME_IMAGE}:{project.harness_version}"
            )
            # The Secrets are read only when the runtime starts; a new hash restarts it on a change.
            secrets = sorted({**gateway_data, **sandbox_data}.items())
            digest = hashlib.sha256(repr(secrets).encode()).hexdigest()[:16]
            template["metadata"].setdefault("annotations", {})[CONFIG_HASH_ANNOTATION] = digest
            env = template["spec"]["containers"][0]["env"]
            next(e for e in env if e["name"] == "ASF_PROJECT_ID")["value"] = str(project.id)
        if manifest["kind"] == "ConfigMap":
            manifest["data"] = {
                AGENTS_FILE: dump_agents(project.agents),
                PERMISSION_POLICIES_FILE: dump_policies(project.permission_policies),
            }
        # `data`, not `stringData`: `stringData` is write-only, so server-side apply can't track
        # or restore the keys it sets.
        if manifest["metadata"].get("name") == "llm-gateway":
            manifest["data"] = gateway_data
        if manifest["metadata"].get("name") == "sandbox-service":
            manifest["data"] = sandbox_data
        if manifest["metadata"].get("name") == "runtime-to-gateway":
            to_gateway = manifest["spec"]["egress"][1]
            to_gateway["to"][0]["ipBlock"]["cidr"] = str(gateway.cidr)
            to_gateway["ports"][0]["port"] = gateway.base_url.port
    manifests[0]["metadata"]["name"] = namespace_name(project.slug)
    return manifests


def runtime_running(deployment: dict[str, Any]) -> bool:
    """Whether the runtime's current version is up; raises once Kubernetes stops waiting for it."""
    status = deployment.get("status") or {}
    wanted = deployment["spec"]["replicas"]
    if (
        status.get("observedGeneration", 0) >= deployment["metadata"]["generation"]
        and status.get("replicas", 0) == wanted
        and status.get("updatedReplicas", 0) == wanted
        and status.get("availableReplicas", 0) == wanted
    ):
        return True
    progressing = next(
        (c for c in status.get("conditions") or [] if c["type"] == "Progressing"), {}
    )
    if progressing.get("reason") == "ProgressDeadlineExceeded":
        raise ResourcesNotStartingError
    return False


def is_owned(metadata: client.V1ObjectMeta, project: ProjectRef) -> bool:
    return (metadata.labels or {}).get(PROJECT_ID_LABEL) == str(project.id)


@contextmanager
def translate_errors() -> Iterator[None]:
    # Kubernetes error bodies can echo request details, so only their status is logged.
    try:
        yield
    except HTTPError as exc:
        log.warning("cluster_unreachable", log_id="b674a5", error_type=type(exc).__name__)
        raise ResourcesUnavailableError from exc
    except ApiException as exc:
        log.warning("cluster_rejected", log_id="9db2a7", status_code=exc.status)
        raise ResourcesRejectedError from exc


class KubernetesResources:
    """Project resources, and where each project's runtime answers.

    Never execs into pods or reads their files.
    """

    def __init__(
        self,
        api_client: client.ApiClient,
        gateway: RuntimeGatewaySettings,
        sandboxes: RuntimeSandboxSettings,
    ) -> None:
        self._api_client = api_client
        self._gateway = gateway
        self._sandboxes = sandboxes
        self._core = client.CoreV1Api(api_client)
        self._networking = client.NetworkingV1Api(api_client)
        self._apps = client.AppsV1Api(api_client)

    def _create_object(self, manifest: dict[str, Any], namespace: str) -> str:
        """The new object's uid."""
        try:
            (created,) = utils.create_from_dict(
                self._api_client, manifest, namespace=namespace, _request_timeout=REQUEST_TIMEOUT
            )
        except utils.FailToCreateError as exc:
            # One object per call, so the library's wrapper holds exactly one API error; unwrapped,
            # it is handled like any other call's.
            raise exc.api_exceptions[0] from exc
        return created.metadata.uid

    def _apply(
        self, patch: Callable[..., object], *names: str, manifest: dict[str, Any]
    ) -> dict[str, Any]:
        """The object as it now is, status included."""
        # Server-side apply creates the object or puts back whatever was changed since; forcing
        # takes over fields someone else has set.
        applied = patch(
            *names,
            manifest,
            field_manager=FIELD_MANAGER,
            force=True,
            _content_type=APPLY_PATCH,
            _request_timeout=REQUEST_TIMEOUT,
        )
        return cast(dict[str, Any], self._api_client.sanitize_for_serialization(applied))

    def _read_metadata(self, name: str) -> client.V1ObjectMeta | None:
        """None when the namespace is missing."""
        try:
            namespace = self._core.read_namespace(name, _request_timeout=REQUEST_TIMEOUT)
        except ApiException as exc:
            if exc.status == 404:
                return None
            raise
        return namespace.metadata or client.V1ObjectMeta()

    def ensure(self, project: ProjectRef) -> bool:
        name = namespace_name(project.slug)
        namespace_manifest, *namespaced_manifests = render_manifests(
            project, self._gateway, self._sandboxes
        )
        with translate_errors():
            try:
                uid = self._create_object(namespace_manifest, name)
            except ApiException as exc:
                if exc.status != 409:
                    raise
                metadata = self._read_metadata(name)
                if metadata is None or not is_owned(metadata, project):
                    log.warning("namespace_not_owned", log_id="daf122", namespace=name)
                    raise ResourcesConflictError from exc
                if metadata.deletion_timestamp is not None:
                    raise ResourcesUnavailableError from exc
                uid = metadata.uid
            # Only after the ownership check, and only to the namespace checked (a uid that no
            # longer matches is refused): applying would otherwise take over a namespace another
            # project owns. It puts back labels changed by hand, Pod Security included.
            namespace_manifest["metadata"]["uid"] = uid
            self._apply(self._core.patch_namespace, name, manifest=namespace_manifest)
            patches = {
                "NetworkPolicy": self._networking.patch_namespaced_network_policy,
                "ServiceAccount": self._core.patch_namespaced_service_account,
                "Secret": self._core.patch_namespaced_secret,
                "ConfigMap": self._core.patch_namespaced_config_map,
                "Service": self._core.patch_namespaced_service,
                "Deployment": self._apps.patch_namespaced_deployment,
            }
            applied = {
                manifest["kind"]: self._apply(
                    patches[manifest["kind"]],
                    manifest["metadata"]["name"],
                    name,
                    manifest=manifest,
                )
                for manifest in namespaced_manifests
            }
        log.info("namespace_ensured", log_id="bc2498", namespace=name)
        return runtime_running(applied["Deployment"])

    def remove(self, project: ProjectRef) -> bool:
        name = namespace_name(project.slug)
        with translate_errors():
            metadata = self._read_metadata(name)
            if metadata is None:
                return True
            if not is_owned(metadata, project):
                log.warning("namespace_not_owned", log_id="ee9a66", namespace=name)
                return True
            if metadata.deletion_timestamp is not None:
                return False
            # The uid precondition makes sure only the namespace that was checked is deleted.
            options = client.V1DeleteOptions(preconditions=client.V1Preconditions(uid=metadata.uid))
            try:
                self._core.delete_namespace(name, body=options, _request_timeout=REQUEST_TIMEOUT)
            except ApiException as exc:
                if exc.status == 404:
                    return True
                # 409: already terminating, or the uid no longer matches; look again next time.
                if exc.status != 409:
                    raise
        log.info("namespace_removal_started", log_id="112b84", namespace=name)
        # Deletion finishes in the background; the namespace is gone only once a later read says so.
        return False

    def url(self, slug: str, /) -> str:
        return f"http://runtime.{namespace_name(slug)}.svc:{RUNTIME_PORT}"
