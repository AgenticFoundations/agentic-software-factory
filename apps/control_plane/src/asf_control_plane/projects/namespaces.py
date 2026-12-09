import copy
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from pathlib import Path
from typing import Annotated, Any

import structlog
import yaml
from fastapi import Depends
from kubernetes import client, utils
from kubernetes.client.exceptions import ApiException
from urllib3.exceptions import HTTPError

from asf_control_plane.dependencies import get_kube_client
from asf_control_plane.errors import ControlPlaneError
from asf_control_plane.projects.entities import ProjectRecord
from asf_control_plane.projects.errors import (
    ClusterRejectedError,
    ClusterUnavailableError,
    SlugTakenError,
)

log = structlog.stdlib.get_logger(__name__)

MANAGED_BY_LABEL = "app.kubernetes.io/managed-by"
PROJECT_ID_LABEL = "asf.dev/project-id"
# Seconds per Kubernetes call; without it, a silent API server holds a request thread for minutes.
REQUEST_TIMEOUT = 10


MANIFESTS = list(yaml.safe_load_all((Path(__file__).parent / "namespace.yaml").read_text()))


def namespace_name(project: ProjectRecord) -> str:
    return f"asf-{project.slug}"


def project_manifests(project: ProjectRecord) -> list[dict[str, Any]]:
    manifests = copy.deepcopy(MANIFESTS)
    labels = {MANAGED_BY_LABEL: "asf", PROJECT_ID_LABEL: str(project.id)}
    for manifest in manifests:
        manifest["metadata"].setdefault("labels", {}).update(labels)
    manifests[0]["metadata"]["name"] = namespace_name(project)
    return manifests


@contextmanager
def cluster_errors() -> Iterator[None]:
    # Kubernetes error bodies can echo request details, so only their status is logged.
    try:
        yield
    except HTTPError as exc:
        log.warning("cluster_unreachable", log_id="b674a5", error_type=type(exc).__name__)
        raise ClusterUnavailableError from exc
    except ApiException as exc:
        log.warning("cluster_rejected", log_id="9db2a7", status_code=exc.status)
        raise ClusterRejectedError from exc


class ProjectNamespaces:
    """Creates and deletes project namespaces. Never execs into pods or reads their files."""

    def __init__(self, api_client: client.ApiClient) -> None:
        self._api_client = api_client
        self._core = client.CoreV1Api(api_client)

    def _create(self, manifest: dict[str, Any], namespace: str) -> None:
        try:
            utils.create_from_dict(
                self._api_client, manifest, namespace=namespace, _request_timeout=REQUEST_TIMEOUT
            )
        except utils.FailToCreateError as exc:
            # The client wraps the API's error; unwrapped, it is handled like any other call's.
            raise exc.api_exceptions[0] from exc

    def create(self, project: ProjectRecord) -> None:
        name = namespace_name(project)
        namespace, *contents = project_manifests(project)
        with cluster_errors():
            try:
                self._create(namespace, name)
            except ApiException as exc:
                if exc.status == 409:
                    raise SlugTakenError from exc
                raise
        try:
            with cluster_errors():
                for manifest in contents:
                    self._create(manifest, name)
        except ControlPlaneError:
            # If this cleanup fails too, the namespace is left for the reconciler to report.
            with suppress(ControlPlaneError):
                self.delete(project)
            raise
        log.info("namespace_created", log_id="6959f0", namespace=name)

    def delete(self, project: ProjectRecord) -> None:
        """Deletes the project's namespace, leaving a missing or foreign one alone."""
        name = namespace_name(project)
        with cluster_errors():
            try:
                found = self._core.read_namespace(name, _request_timeout=REQUEST_TIMEOUT).metadata
            except ApiException as exc:
                if exc.status == 404:
                    return
                raise
            # The client types metadata as optional; the API always returns it.
            found = found or client.V1ObjectMeta()
            if (found.labels or {}).get(PROJECT_ID_LABEL) != str(project.id):
                log.warning("namespace_not_owned", log_id="ee9a66", namespace=name)
                return
            # The uid precondition makes sure only the namespace that was checked is deleted.
            options = client.V1DeleteOptions(preconditions=client.V1Preconditions(uid=found.uid))
            try:
                self._core.delete_namespace(name, body=options, _request_timeout=REQUEST_TIMEOUT)
            except ApiException as exc:
                # 409: the uid no longer matches, so the checked namespace is already gone.
                if exc.status in {404, 409}:
                    return
                raise
        log.info("namespace_deleted", log_id="43b93e", namespace=name)


def get_project_namespaces(
    api_client: Annotated[client.ApiClient, Depends(get_kube_client)],
) -> ProjectNamespaces:
    return ProjectNamespaces(api_client)


NamespacesDep = Annotated[ProjectNamespaces, Depends(get_project_namespaces)]
