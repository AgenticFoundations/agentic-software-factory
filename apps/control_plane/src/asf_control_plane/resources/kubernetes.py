import copy
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import structlog
import yaml
from kubernetes import client, utils
from kubernetes import config as kube_config
from kubernetes.client.exceptions import ApiException
from kubernetes.dynamic import DynamicClient
from urllib3.exceptions import HTTPError

from asf_control_plane.resources.interface import (
    ProjectRef,
    ResourcesConflictError,
    ResourcesRejectedError,
    ResourcesUnavailableError,
)

log = structlog.stdlib.get_logger(__name__)

MANAGED_BY_LABEL = "app.kubernetes.io/managed-by"
PROJECT_ID_LABEL = "asf.dev/project-id"
# Seconds per Kubernetes call; without it, a silent API server can hold a request thread
# indefinitely.
REQUEST_TIMEOUT = 10
FIELD_MANAGER = "asf-control-plane"

MANIFEST_TEMPLATE = list(
    yaml.safe_load_all((Path(__file__).parent / "kubernetes.yaml").read_text())
)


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


def namespace_name(project: ProjectRef) -> str:
    return f"asf-{project.slug}"


def render_manifests(project: ProjectRef) -> list[dict[str, Any]]:
    manifests = copy.deepcopy(MANIFEST_TEMPLATE)
    labels = {MANAGED_BY_LABEL: "asf", PROJECT_ID_LABEL: str(project.id)}
    for manifest in manifests:
        manifest["metadata"].setdefault("labels", {}).update(labels)
    manifests[0]["metadata"]["name"] = namespace_name(project)
    return manifests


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
    """Never execs into pods or reads their files."""

    def __init__(self, api_client: client.ApiClient) -> None:
        self._api_client = api_client
        self._core = client.CoreV1Api(api_client)
        self._dynamic: DynamicClient | None = None

    def _create_object(self, manifest: dict[str, Any], namespace: str) -> None:
        try:
            utils.create_from_dict(
                self._api_client, manifest, namespace=namespace, _request_timeout=REQUEST_TIMEOUT
            )
        except utils.FailToCreateError as exc:
            # One object per call, so the library's wrapper holds exactly one API error; unwrapped,
            # it is handled like any other call's.
            raise exc.api_exceptions[0] from exc

    def _apply(self, manifest: dict[str, Any], namespace: str) -> None:
        # Server-side apply creates the object, or puts back whatever was changed since; forcing
        # takes over fields someone else has set.
        if self._dynamic is None:
            self._dynamic = DynamicClient(self._api_client)
        resource = self._dynamic.resources.get(
            api_version=manifest["apiVersion"], kind=manifest["kind"]
        )
        self._dynamic.server_side_apply(
            resource,
            body=manifest,
            namespace=namespace,
            field_manager=FIELD_MANAGER,
            force_conflicts=True,
            _request_timeout=REQUEST_TIMEOUT,
        )

    def _read_metadata(self, name: str) -> client.V1ObjectMeta | None:
        """None when the namespace is missing."""
        try:
            namespace = self._core.read_namespace(name, _request_timeout=REQUEST_TIMEOUT)
        except ApiException as exc:
            if exc.status == 404:
                return None
            raise
        return namespace.metadata or client.V1ObjectMeta()

    def ensure(self, project: ProjectRef) -> None:
        name = namespace_name(project)
        namespace_manifest, *namespaced_manifests = render_manifests(project)
        with translate_errors():
            try:
                self._create_object(namespace_manifest, name)
            except ApiException as exc:
                if exc.status != 409:
                    raise
                metadata = self._read_metadata(name)
                if metadata is None or not is_owned(metadata, project):
                    log.warning("namespace_not_owned", log_id="daf122", namespace=name)
                    raise ResourcesConflictError from exc
                if metadata.deletion_timestamp is not None:
                    raise ResourcesUnavailableError from exc
            for manifest in namespaced_manifests:
                self._apply(manifest, name)
        log.info("namespace_ensured", log_id="bc2498", namespace=name)

    def remove(self, project: ProjectRef) -> None:
        name = namespace_name(project)
        with translate_errors():
            metadata = self._read_metadata(name)
            if metadata is None:
                return
            if not is_owned(metadata, project):
                log.warning("namespace_not_owned", log_id="ee9a66", namespace=name)
                return
            # The uid precondition makes sure only the namespace that was checked is deleted.
            options = client.V1DeleteOptions(preconditions=client.V1Preconditions(uid=metadata.uid))
            try:
                self._core.delete_namespace(name, body=options, _request_timeout=REQUEST_TIMEOUT)
            except ApiException as exc:
                # 409: already terminating, or the uid no longer matches; either way the checked
                # namespace is going or gone.
                if exc.status in {404, 409}:
                    return
                raise
        log.info("namespace_deleted", log_id="43b93e", namespace=name)
