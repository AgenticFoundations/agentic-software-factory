from collections.abc import Iterator
from typing import Any
from uuid import uuid4

import pytest
import yaml
from asf_control_plane.projects.entities import ProjectRecord
from asf_control_plane.projects.errors import (
    ClusterRejectedError,
    ClusterUnavailableError,
    SlugTakenError,
)
from asf_control_plane.projects.namespaces import ProjectNamespaces
from kubernetes import client, config
from kubernetes.client.exceptions import ApiException
from testcontainers.community.k3s import K3SContainer
from urllib3.exceptions import ProtocolError

K3S_IMAGE = "rancher/k3s:v1.36.4-k3s1"


@pytest.fixture(scope="module")
def api_client() -> Iterator[client.ApiClient]:
    with K3SContainer(K3S_IMAGE) as k3s:
        yield config.new_client_from_config_dict(yaml.safe_load(k3s.config_yaml()))


@pytest.fixture
def namespaces(api_client: client.ApiClient) -> ProjectNamespaces:
    return ProjectNamespaces(api_client)


def new_project() -> ProjectRecord:
    return ProjectRecord(id=uuid4(), slug=f"p-{uuid4().hex[:8]}")


def as_dict(api_client: client.ApiClient, resource: object) -> dict[str, Any]:
    serialized = api_client.sanitize_for_serialization(resource)
    assert isinstance(serialized, dict)
    return serialized


def namespace_phase(api_client: client.ApiClient, name: str) -> str | None:
    try:
        namespace = client.CoreV1Api(api_client).read_namespace(name)
    except ApiException as exc:
        if exc.status == 404:
            return None
        raise
    return as_dict(api_client, namespace)["status"]["phase"]


def is_gone_or_terminating(api_client: client.ApiClient, name: str) -> bool:
    return namespace_phase(api_client, name) in {None, "Terminating"}


def test_create_provisions_a_locked_down_namespace(
    namespaces: ProjectNamespaces, api_client: client.ApiClient
) -> None:
    project = new_project()
    namespaces.create(project)
    name = f"asf-{project.slug}"
    core = client.CoreV1Api(api_client)
    labels = {"app.kubernetes.io/managed-by": "asf", "asf.dev/project-id": str(project.id)}
    namespace = as_dict(api_client, core.read_namespace(name))
    restricted = {"pod-security.kubernetes.io/enforce": "restricted"}
    assert namespace["metadata"]["labels"].items() >= (labels | restricted).items()
    deny_all = as_dict(
        api_client,
        client.NetworkingV1Api(api_client).read_namespaced_network_policy("deny-all", name),
    )
    assert deny_all["spec"] == {"podSelector": {}, "policyTypes": ["Ingress", "Egress"]}
    assert deny_all["metadata"]["labels"] == labels


def test_create_refuses_an_existing_namespace(namespaces: ProjectNamespaces) -> None:
    project = new_project()
    namespaces.create(project)
    with pytest.raises(SlugTakenError):
        namespaces.create(ProjectRecord(id=uuid4(), slug=project.slug))


def test_create_removes_a_half_made_namespace(
    namespaces: ProjectNamespaces, api_client: client.ApiClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def reject(*_args: object, **_kwargs: object) -> None:
        raise ApiException(status=500)

    monkeypatch.setattr(client.NetworkingV1Api, "create_namespaced_network_policy", reject)
    project = new_project()
    with pytest.raises(ClusterRejectedError):
        namespaces.create(project)
    assert is_gone_or_terminating(api_client, f"asf-{project.slug}")


def test_create_removes_a_namespace_whose_response_was_lost(
    namespaces: ProjectNamespaces, api_client: client.ApiClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    create_namespace = client.CoreV1Api(api_client).create_namespace

    def create_then_lose_the_response(
        _api: client.CoreV1Api, body: client.V1Namespace, **_kwargs: object
    ) -> None:
        create_namespace(body)
        raise ProtocolError

    monkeypatch.setattr(client.CoreV1Api, "create_namespace", create_then_lose_the_response)
    project = new_project()
    with pytest.raises(ClusterUnavailableError):
        namespaces.create(project)
    assert is_gone_or_terminating(api_client, f"asf-{project.slug}")


def test_delete_removes_the_namespace(
    namespaces: ProjectNamespaces, api_client: client.ApiClient
) -> None:
    project = new_project()
    namespaces.create(project)
    namespaces.delete(project)
    assert is_gone_or_terminating(api_client, f"asf-{project.slug}")
    namespaces.delete(project)


def test_delete_leaves_a_namespace_owned_by_another_project(
    namespaces: ProjectNamespaces, api_client: client.ApiClient
) -> None:
    project = new_project()
    namespaces.create(project)
    namespaces.delete(ProjectRecord(id=uuid4(), slug=project.slug))
    assert namespace_phase(api_client, f"asf-{project.slug}") == "Active"


@pytest.mark.parametrize(
    "action",
    [pytest.param("create", id="create"), pytest.param("delete", id="delete")],
)
def test_an_unreachable_cluster_is_reported(action: str) -> None:
    configuration = client.Configuration()
    configuration.host = "http://127.0.0.1:9"
    configuration.retries = False
    unreachable = ProjectNamespaces(client.ApiClient(configuration))
    with pytest.raises(ClusterUnavailableError):
        getattr(unreachable, action)(new_project())
