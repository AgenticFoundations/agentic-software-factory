"""Project and sandbox lifecycle on Kubernetes. Creates and deletes; never execs or reads files.

State lives in Kubernetes itself (namespaces, labels), so there is nothing to keep in sync.
"""

import time
from dataclasses import dataclass

import structlog
from kubernetes import client, config, utils
from pydantic_settings import BaseSettings, SettingsConfigDict
from urllib3.exceptions import HTTPError

from asf_control_plane.cluster.manifests import (
    SANDBOX_ROLE,
    namespace_name,
    project_manifests,
    sandbox_manifest,
)

log = structlog.stdlib.get_logger(__name__)
SANDBOX_SELECTOR = ",".join(f"{key}={value}" for key, value in SANDBOX_ROLE.items())


class ClusterSettings(BaseSettings):
    """Where the cluster is and which sandbox image to run. Read from ASF_K8S_* env vars."""

    model_config = SettingsConfigDict(env_prefix="ASF_K8S_", extra="ignore")

    context: str = "k3d-asf"
    sandbox_image: str = "asf-sandbox:dev"
    sandbox_ready_seconds: float = 90


class ClusterError(Exception):
    """Base class. `status` is the HTTP status the API should return."""

    status = 502
    message = "The cluster rejected the request."


class ProjectNotFoundError(ClusterError):
    status, message = 404, "Project not found."


class ProjectExistsError(ClusterError):
    status, message = 409, "Project already exists (or is still being deleted)."


class SandboxNotFoundError(ClusterError):
    status, message = 404, "Sandbox not found."


class SandboxLimitReachedError(ClusterError):
    status, message = 409, "The project already has its maximum number of sandboxes."


class SandboxNotReadyError(ClusterError):
    status, message = 504, "The sandbox did not become ready in time."


class ClusterUnavailableError(ClusterError):
    status, message = 503, "The cluster is unreachable. Try again later."


@dataclass(frozen=True)
class SandboxInfo:
    name: str
    phase: str


def _translate(exc: Exception, not_found: type[ClusterError]) -> ClusterError:
    """Map Kubernetes failures to our errors. Details are logged, never returned."""
    log.warning("kubernetes_request_failed", log_id="5c1e7b", exc_info=exc)
    if isinstance(exc, HTTPError):
        return ClusterUnavailableError()
    if isinstance(exc, client.ApiException):
        if exc.status == 404:
            return not_found()
        if exc.status == 403 and "exceeded quota" in str(exc.body):
            return SandboxLimitReachedError()
    return ClusterError()


def _sandbox_info(pod: client.V1Pod) -> SandboxInfo:
    """The client types every field as optional; the API always sets name and phase."""
    metadata = pod.metadata or client.V1ObjectMeta()
    status = pod.status or client.V1PodStatus()
    return SandboxInfo(metadata.name or "", status.phase or "Unknown")


def _is_ready(pod: client.V1Pod) -> bool:
    status = pod.status or client.V1PodStatus()
    containers = status.container_statuses or []
    return status.phase == "Running" and bool(containers) and all(c.ready for c in containers)


class Cluster:
    def __init__(self, api_client: client.ApiClient, settings: ClusterSettings) -> None:
        self._api_client = api_client
        self._core = client.CoreV1Api(api_client)
        self._settings = settings

    @classmethod
    def connect(cls, settings: ClusterSettings) -> "Cluster":
        """Use the kubeconfig context from settings (admin rights: lifecycle only, no exec)."""
        configuration = client.Configuration()
        config.load_kube_config(context=settings.context, client_configuration=configuration)
        return cls(client.ApiClient(configuration), settings)

    def create_project(self, project_id: str, max_sandboxes: int) -> None:
        try:
            for manifest in project_manifests(project_id, max_sandboxes):
                utils.create_from_dict(self._api_client, manifest)
        except utils.FailToCreateError as exc:
            if any(error.status == 409 for error in exc.api_exceptions):
                raise ProjectExistsError() from exc
            raise _translate(exc.api_exceptions[0], ProjectNotFoundError) from exc
        except HTTPError as exc:
            raise _translate(exc, ProjectNotFoundError) from exc

    def delete_project(self, project_id: str) -> None:
        """Deletes the namespace and everything in it, files included."""
        try:
            self._core.delete_namespace(namespace_name(project_id))
        except (client.ApiException, HTTPError) as exc:
            raise _translate(exc, ProjectNotFoundError) from exc

    def create_sandbox(self, project_id: str) -> SandboxInfo:
        namespace = namespace_name(project_id)
        self._require_project(namespace)
        manifest = sandbox_manifest(project_id, self._settings.sandbox_image)
        try:
            # The client accepts plain dicts at runtime; its type hints only name V1Pod.
            pod = self._core.create_namespaced_pod(namespace, manifest)  # pyright: ignore[reportArgumentType]
        except (client.ApiException, HTTPError) as exc:
            raise _translate(exc, ProjectNotFoundError) from exc
        return self._wait_until_running(namespace, _sandbox_info(pod).name)

    def list_sandboxes(self, project_id: str) -> list[SandboxInfo]:
        namespace = namespace_name(project_id)
        self._require_project(namespace)
        try:
            pods = self._core.list_namespaced_pod(namespace, label_selector=SANDBOX_SELECTOR)
        except (client.ApiException, HTTPError) as exc:
            raise _translate(exc, ProjectNotFoundError) from exc
        return sorted((_sandbox_info(pod) for pod in pods.items), key=lambda s: s.name)

    def delete_sandbox(self, project_id: str, name: str) -> None:
        """Deletes the pod only; the project's workspace volume (its files) stays."""
        namespace = namespace_name(project_id)
        self._require_project(namespace)
        try:
            pod = self._core.read_namespaced_pod(name, namespace)
            labels = (pod.metadata or client.V1ObjectMeta()).labels or {}
            if labels.get("asf/role") != "sandbox":
                raise SandboxNotFoundError()
            self._core.delete_namespaced_pod(name, namespace)
        except (client.ApiException, HTTPError) as exc:
            raise _translate(exc, SandboxNotFoundError) from exc

    def _require_project(self, namespace: str) -> None:
        try:
            self._core.read_namespace(namespace)
        except (client.ApiException, HTTPError) as exc:
            raise _translate(exc, ProjectNotFoundError) from exc

    def _wait_until_running(self, namespace: str, name: str) -> SandboxInfo:
        deadline = time.monotonic() + self._settings.sandbox_ready_seconds
        while time.monotonic() < deadline:
            try:
                pod = self._core.read_namespaced_pod(name, namespace)
            except (client.ApiException, HTTPError) as exc:
                raise _translate(exc, SandboxNotFoundError) from exc
            if _is_ready(pod):
                return SandboxInfo(name, "Running")
            time.sleep(0.5)
        raise SandboxNotReadyError()
