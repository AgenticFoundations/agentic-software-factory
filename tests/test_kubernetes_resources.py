from collections.abc import Iterator
from typing import Any
from uuid import uuid4

import pytest
import yaml
from asf_control_plane.resources.interface import (
    ProjectRef,
    ResourcesConflictError,
    ResourcesRejectedError,
    ResourcesUnavailableError,
)
from asf_control_plane.resources.kubernetes import KubernetesResources
from kubernetes import client, config
from kubernetes.client.exceptions import ApiException
from testcontainers.community.k3s import K3SContainer

K3S_IMAGE = "rancher/k3s:v1.36.4-k3s1"


@pytest.fixture(scope="module")
def api_client() -> Iterator[client.ApiClient]:
    with K3SContainer(K3S_IMAGE) as k3s:
        yield config.new_client_from_config_dict(yaml.safe_load(k3s.config_yaml()))


@pytest.fixture
def resources(api_client: client.ApiClient) -> KubernetesResources:
    return KubernetesResources(api_client)


def new_project() -> ProjectRef:
    return ProjectRef(id=uuid4(), slug=f"p-{uuid4().hex[:8]}")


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


def test_ensure_creates_a_locked_down_namespace(
    resources: KubernetesResources, api_client: client.ApiClient
) -> None:
    project = new_project()
    resources.ensure(project)
    name = f"asf-{project.slug}"
    labels = {"app.kubernetes.io/managed-by": "asf", "asf.dev/project-id": str(project.id)}
    namespace = as_dict(api_client, client.CoreV1Api(api_client).read_namespace(name))
    restricted = {"pod-security.kubernetes.io/enforce": "restricted"}
    assert namespace["metadata"]["labels"].items() >= (labels | restricted).items()
    deny_all = as_dict(
        api_client,
        client.NetworkingV1Api(api_client).read_namespaced_network_policy("deny-all", name),
    )
    assert deny_all["spec"] == {"podSelector": {}, "policyTypes": ["Ingress", "Egress"]}
    assert deny_all["metadata"]["labels"] == labels


def test_ensure_again_keeps_what_the_project_owns(
    resources: KubernetesResources, api_client: client.ApiClient
) -> None:
    project = new_project()
    resources.ensure(project)
    resources.ensure(project)
    assert namespace_phase(api_client, f"asf-{project.slug}") == "Active"


def test_ensure_restores_a_loosened_network_policy(
    resources: KubernetesResources, api_client: client.ApiClient
) -> None:
    project = new_project()
    name = f"asf-{project.slug}"
    resources.ensure(project)
    allow_all = {"spec": {"ingress": [{}], "egress": [{}]}}
    networking = client.NetworkingV1Api(api_client)
    networking.patch_namespaced_network_policy("deny-all", name, allow_all)
    resources.ensure(project)
    deny_all = as_dict(api_client, networking.read_namespaced_network_policy("deny-all", name))
    assert (deny_all["spec"].get("ingress"), deny_all["spec"].get("egress")) == (None, None)


def test_ensure_asks_to_retry_while_the_namespace_is_being_removed(
    resources: KubernetesResources, api_client: client.ApiClient
) -> None:
    project = new_project()
    name = f"asf-{project.slug}"
    resources.ensure(project)
    core = client.CoreV1Api(api_client)
    # A finalizer the test controls keeps the namespace terminating until it is removed.
    held = client.V1ConfigMap(metadata=client.V1ObjectMeta(name="held", finalizers=["test/hold"]))
    core.create_namespaced_config_map(name, held)
    try:
        assert resources.remove(project) is False
        assert resources.remove(project) is False
        with pytest.raises(ResourcesUnavailableError):
            resources.ensure(project)
    finally:
        core.patch_namespaced_config_map("held", name, {"metadata": {"finalizers": None}})


def test_ensure_restores_the_namespace_labels(
    resources: KubernetesResources, api_client: client.ApiClient
) -> None:
    project = new_project()
    name = f"asf-{project.slug}"
    resources.ensure(project)
    core = client.CoreV1Api(api_client)
    unguarded = {"metadata": {"labels": {"pod-security.kubernetes.io/enforce": None}}}
    core.patch_namespace(name, unguarded)
    resources.ensure(project)
    labels = as_dict(api_client, core.read_namespace(name))["metadata"]["labels"]
    assert labels["pod-security.kubernetes.io/enforce"] == "restricted"


def test_ensure_writes_only_to_the_namespace_it_checked(
    resources: KubernetesResources, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = new_project()
    resources.ensure(project)
    labels = {"asf.dev/project-id": str(project.id)}
    replaced = client.V1Namespace(metadata=client.V1ObjectMeta(labels=labels, uid=str(uuid4())))
    monkeypatch.setattr(client.CoreV1Api, "read_namespace", lambda *_args, **_kwargs: replaced)
    with pytest.raises(ResourcesRejectedError):
        resources.ensure(project)


def test_ensure_refuses_a_name_another_project_owns(resources: KubernetesResources) -> None:
    project = new_project()
    resources.ensure(project)
    with pytest.raises(ResourcesConflictError):
        resources.ensure(ProjectRef(id=uuid4(), slug=project.slug))


def test_ensure_and_remove_leave_an_unlabelled_namespace_alone(
    resources: KubernetesResources, api_client: client.ApiClient
) -> None:
    project = new_project()
    name = f"asf-{project.slug}"
    client.CoreV1Api(api_client).create_namespace(
        client.V1Namespace(metadata=client.V1ObjectMeta(name=name))
    )
    with pytest.raises(ResourcesConflictError):
        resources.ensure(project)
    assert resources.remove(project) is True
    assert namespace_phase(api_client, name) == "Active"


def test_ensure_reports_a_rejected_request(
    resources: KubernetesResources, monkeypatch: pytest.MonkeyPatch
) -> None:
    def reject(*_args: object, **_kwargs: object) -> None:
        raise ApiException(status=500)

    monkeypatch.setattr(client.NetworkingV1Api, "patch_namespaced_network_policy", reject)
    with pytest.raises(ResourcesRejectedError):
        resources.ensure(new_project())


def test_remove_reports_done_only_once_the_namespace_is_gone(
    resources: KubernetesResources, api_client: client.ApiClient
) -> None:
    project = new_project()
    resources.ensure(project)
    assert resources.remove(project) is False
    assert is_gone_or_terminating(api_client, f"asf-{project.slug}")
    assert resources.remove(project) is False
    assert resources.remove(new_project()) is True


def test_remove_leaves_a_namespace_another_project_owns(
    resources: KubernetesResources, api_client: client.ApiClient
) -> None:
    project = new_project()
    resources.ensure(project)
    assert resources.remove(ProjectRef(id=uuid4(), slug=project.slug)) is True
    assert namespace_phase(api_client, f"asf-{project.slug}") == "Active"


@pytest.mark.parametrize(
    "action",
    [pytest.param("ensure", id="ensure"), pytest.param("remove", id="remove")],
)
def test_an_unreachable_cluster_is_reported(action: str) -> None:
    configuration = client.Configuration()
    configuration.host = "http://127.0.0.1:9"
    configuration.retries = False
    unreachable = KubernetesResources(client.ApiClient(configuration))
    with pytest.raises(ResourcesUnavailableError):
        getattr(unreachable, action)(new_project())
