import base64
import dataclasses
import time
from collections.abc import Iterator
from typing import Any
from uuid import uuid4

import pytest
import yaml
from asf_contracts.agents import PublishedAgent
from asf_contracts.policies import PermissionPolicy
from asf_contracts.project import ProjectSettings
from asf_control_plane.resources.errors import (
    ResourcesConflictError,
    ResourcesNotStartingError,
    ResourcesRejectedError,
    ResourcesUnavailableError,
)
from asf_control_plane.resources.interface import ProjectRef
from asf_control_plane.resources.kubernetes import (
    KubernetesResources,
    RuntimeGatewaySettings,
    RuntimeSandboxSettings,
    render_manifests,
    runtime_running,
)
from kubernetes import client, config
from kubernetes.client.exceptions import ApiException
from pydantic import SecretStr
from testcontainers.community.k3s import K3SContainer

K3S_IMAGE = "rancher/k3s:v1.36.4-k3s1"
GATEWAY = RuntimeGatewaySettings.model_validate(
    {
        "base_url": "http://gateway.test:4080/v1",
        "cidr": "192.0.2.10/32",
        "ASF_LLM_API_KEY": uuid4().hex,
    }
)


SANDBOX_KEY = uuid4().hex
SANDBOXES = RuntimeSandboxSettings.model_validate(
    {
        "api_url": "http://opensandbox-server.opensandbox-system.svc",
        "ASF_SANDBOX_API_KEY": SANDBOX_KEY,
    }
)


@pytest.fixture(scope="module")
def api_client() -> Iterator[client.ApiClient]:
    with K3SContainer(K3S_IMAGE) as k3s:
        yield config.new_client_from_config_dict(yaml.safe_load(k3s.config_yaml()))


@pytest.fixture
def resources(api_client: client.ApiClient) -> KubernetesResources:
    return KubernetesResources(api_client, GATEWAY, SANDBOXES)


SETTINGS = ProjectSettings(requirements_draft_timeout_minutes=60)
POLICIES = (
    PermissionPolicy(name="read_only", description="Reads files and fetches branches."),
    PermissionPolicy(name="code", description="Also edits code and pushes."),
)


def new_project() -> ProjectRef:
    return ProjectRef(
        id=uuid4(),
        slug=f"p-{uuid4().hex[:8]}",
        harness_version="1.2.3",
        agents=(),
        permission_policies=POLICIES,
        settings=SETTINGS,
        sandbox_count=0,
    )


def same_slug_other_project(project: ProjectRef) -> ProjectRef:
    return ProjectRef(
        id=uuid4(),
        slug=project.slug,
        harness_version=project.harness_version,
        agents=(),
        permission_policies=(),
        settings=SETTINGS,
        sandbox_count=0,
    )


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
        resources.ensure(same_slug_other_project(project))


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
    assert resources.remove(same_slug_other_project(project)) is True
    assert namespace_phase(api_client, f"asf-{project.slug}") == "Active"


@pytest.mark.parametrize(
    "action",
    [pytest.param("ensure", id="ensure"), pytest.param("remove", id="remove")],
)
def test_an_unreachable_cluster_is_reported(action: str) -> None:
    configuration = client.Configuration()
    configuration.host = "http://127.0.0.1:9"
    configuration.retries = False
    unreachable = KubernetesResources(client.ApiClient(configuration), GATEWAY, SANDBOXES)
    with pytest.raises(ResourcesUnavailableError):
        getattr(unreachable, action)(new_project())


def read_runtime(api_client: client.ApiClient, kind: str, namespace: str) -> dict[str, Any]:
    apps, core = client.AppsV1Api(api_client), client.CoreV1Api(api_client)
    networking = client.NetworkingV1Api(api_client)
    readers = {
        "deployment": lambda: apps.read_namespaced_deployment("runtime", namespace),
        "service": lambda: core.read_namespaced_service("runtime", namespace),
        "serviceaccount": lambda: core.read_namespaced_service_account("runtime", namespace),
        "secret": lambda: core.read_namespaced_secret("llm-gateway", namespace),
        "runtime-from-control-plane": lambda: networking.read_namespaced_network_policy(
            "runtime-from-control-plane", namespace
        ),
        "runtime-to-gateway": lambda: networking.read_namespaced_network_policy(
            "runtime-to-gateway", namespace
        ),
    }
    return as_dict(api_client, readers[kind]())


def has_runtime_pod(api_client: client.ApiClient, namespace: str) -> bool:
    pods = client.CoreV1Api(api_client).list_namespaced_pod(
        namespace, label_selector="app.kubernetes.io/name=runtime"
    )
    return bool(as_dict(api_client, pods)["items"])


def test_ensure_starts_the_runtime_at_the_project_version(
    resources: KubernetesResources, api_client: client.ApiClient
) -> None:
    project = new_project()
    # The image for this version doesn't exist, so the runtime never becomes available.
    assert resources.ensure(project) is False
    name = f"asf-{project.slug}"
    pod_spec = read_runtime(api_client, "deployment", name)["spec"]["template"]["spec"]
    assert pod_spec["containers"][0]["image"] == "ghcr.io/agenticfoundations/asf-runtime:1.2.3"
    assert pod_spec["automountServiceAccountToken"] is False
    service = read_runtime(api_client, "service", name)["spec"]
    assert (service["type"], service["selector"]) == (
        "ClusterIP",
        {"app.kubernetes.io/name": "runtime"},
    )
    assert read_runtime(api_client, "serviceaccount", name)["automountServiceAccountToken"] is False
    ingress = read_runtime(api_client, "runtime-from-control-plane", name)["spec"]["ingress"]
    assert ingress[0]["from"][0]["podSelector"] == {"matchLabels": {"app": "control-plane"}}
    # Pod Security admission rejects a non-compliant pod when it is created, so the pod appears
    # only if it passes `restricted`; its image need not exist.
    deadline = time.monotonic() + 60
    while not has_runtime_pod(api_client, name):
        assert time.monotonic() < deadline, "the runtime pod was never admitted"
        time.sleep(1)


def read_gateway_secret(api_client: client.ApiClient, namespace: str) -> dict[str, str]:
    data = read_runtime(api_client, "secret", namespace)["data"]
    return {key: base64.b64decode(value).decode() for key, value in data.items()}


def gateway_hash(api_client: client.ApiClient, namespace: str) -> str:
    template = read_runtime(api_client, "deployment", namespace)["spec"]["template"]
    return template["metadata"]["annotations"]["asf.dev/config-hash"]


def test_ensure_gives_the_runtime_the_gateway_address_and_key(
    resources: KubernetesResources, api_client: client.ApiClient
) -> None:
    project = new_project()
    name = f"asf-{project.slug}"
    resources.ensure(project)
    assert read_gateway_secret(api_client, name) == {
        "ASF_LLM_BASE_URL": "http://gateway.test:4080/v1",
        "ASF_LLM_API_KEY": GATEWAY.api_key.get_secret_value(),
    }
    template = read_runtime(api_client, "deployment", name)["spec"]["template"]
    assert {"secretRef": {"name": "llm-gateway"}} in template["spec"]["containers"][0]["envFrom"]
    assert read_runtime(api_client, "runtime-to-gateway", name)["spec"]["egress"] == [
        {
            "to": [
                {
                    "namespaceSelector": {
                        "matchLabels": {"kubernetes.io/metadata.name": "kube-system"}
                    },
                    "podSelector": {"matchLabels": {"k8s-app": "kube-dns"}},
                }
            ],
            "ports": [{"port": 53, "protocol": "UDP"}, {"port": 53, "protocol": "TCP"}],
        },
        {
            "to": [{"ipBlock": {"cidr": "192.0.2.10/32"}}],
            "ports": [{"port": 4080, "protocol": "TCP"}],
        },
    ]


def test_ensure_restores_a_changed_gateway_secret(
    resources: KubernetesResources, api_client: client.ApiClient
) -> None:
    project = new_project()
    name = f"asf-{project.slug}"
    resources.ensure(project)
    expected = read_gateway_secret(api_client, name)
    changed = {"data": {"ASF_LLM_API_KEY": base64.b64encode(b"changed").decode()}}
    client.CoreV1Api(api_client).patch_namespaced_secret("llm-gateway", name, changed)
    resources.ensure(project)
    assert read_gateway_secret(api_client, name) == expected


def test_a_new_gateway_key_restarts_the_runtime(
    resources: KubernetesResources, api_client: client.ApiClient
) -> None:
    project = new_project()
    name = f"asf-{project.slug}"
    resources.ensure(project)
    before = gateway_hash(api_client, name)
    rotated = GATEWAY.model_copy(update={"api_key": SecretStr(uuid4().hex)})
    KubernetesResources(api_client, rotated, SANDBOXES).ensure(project)
    assert gateway_hash(api_client, name) != before


def read_published(api_client: client.ApiClient, namespace: str, file: str) -> object:
    config_map = client.CoreV1Api(api_client).read_namespaced_config_map(
        "runtime-config", namespace
    )
    return yaml.safe_load(as_dict(api_client, config_map)["data"][file])


def test_ensure_publishes_the_projects_agents_policies_and_settings_to_its_runtime(
    resources: KubernetesResources, api_client: client.ApiClient
) -> None:
    project = new_project()
    name = f"asf-{project.slug}"
    resources.ensure(project)
    assert read_published(api_client, name, "agents.yaml") == []
    assert read_published(api_client, name, "policies.yaml") == [
        {"name": "read_only", "description": "Reads files and fetches branches."},
        {"name": "code", "description": "Also edits code and pushes."},
    ]
    assert read_published(api_client, name, "project.yaml") == {
        "requirements_draft_timeout_minutes": 60
    }
    pod_spec = read_runtime(api_client, "deployment", name)["spec"]["template"]["spec"]
    container = pod_spec["containers"][0]
    assert {"name": "ASF_AGENTS_PATH", "value": "/etc/asf/config/agents.yaml"} in container["env"]
    assert {
        "name": "ASF_PERMISSION_POLICIES_PATH",
        "value": "/etc/asf/config/policies.yaml",
    } in container["env"]
    assert {
        "name": "ASF_PROJECT_SETTINGS_PATH",
        "value": "/etc/asf/config/project.yaml",
    } in container["env"]
    assert {"name": "ASF_DATA_PATH", "value": "/var/lib/asf"} in container["env"]
    assert {"name": "SQLITE_TMPDIR", "value": "/var/lib/asf"} in container["env"]
    assert container["resources"]["limits"]["ephemeral-storage"] == "2Gi"
    assert container["volumeMounts"] == [
        {"name": "config", "mountPath": "/etc/asf/config", "readOnly": True},
        {"name": "data", "mountPath": "/var/lib/asf"},
    ]
    assert pod_spec["volumes"][0]["configMap"]["name"] == "runtime-config"
    assert pod_spec["volumes"][1] == {
        "name": "data",
        "persistentVolumeClaim": {"claimName": "data"},
    }


def test_agent_changes_reach_the_runtime_without_a_restart(
    resources: KubernetesResources, api_client: client.ApiClient
) -> None:
    project = new_project()
    name = f"asf-{project.slug}"
    resources.ensure(project)
    agent = PublishedAgent(
        id=uuid4(),
        agent_key="chat",
        name="chat-1",
        system_prompt="Be brief.",
        tools=(),
        capabilities=("chat",),
        skills=(),
        permission_policy="code",
    )
    generation = read_runtime(api_client, "deployment", name)["metadata"]["generation"]
    resources.ensure(dataclasses.replace(project, agents=(agent,)))
    assert read_runtime(api_client, "deployment", name)["metadata"]["generation"] == generation
    assert read_published(api_client, name, "agents.yaml") == [
        {
            "id": str(agent.id),
            "agent_key": "chat",
            "name": "chat-1",
            "system_prompt": "Be brief.",
            "tools": [],
            "tool_overrides": {},
            "capabilities": ["chat"],
            "skills": [],
            "permission_policy": "code",
        }
    ]


def test_a_settings_change_reaches_the_runtime_without_a_restart(
    resources: KubernetesResources, api_client: client.ApiClient
) -> None:
    project = new_project()
    name = f"asf-{project.slug}"
    resources.ensure(project)
    generation = read_runtime(api_client, "deployment", name)["metadata"]["generation"]
    changed = ProjectSettings(requirements_draft_timeout_minutes=15)
    resources.ensure(dataclasses.replace(project, settings=changed))
    assert read_runtime(api_client, "deployment", name)["metadata"]["generation"] == generation
    assert read_published(api_client, name, "project.yaml") == {
        "requirements_draft_timeout_minutes": 15
    }


def test_the_runtime_keeps_its_data_on_a_volume_one_pod_mounts_at_a_time(
    resources: KubernetesResources, api_client: client.ApiClient
) -> None:
    project = new_project()
    name = f"asf-{project.slug}"
    resources.ensure(project)
    claim = as_dict(
        api_client,
        client.CoreV1Api(api_client).read_namespaced_persistent_volume_claim("data", name),
    )
    assert claim["spec"]["accessModes"] == ["ReadWriteOnce"]
    assert claim["spec"]["resources"]["requests"] == {"storage": "2Gi"}
    spec = read_runtime(api_client, "deployment", name)["spec"]
    assert spec["strategy"] == {"type": "Recreate"}
    assert spec["template"]["spec"]["securityContext"]["fsGroup"] == 10001


def test_a_runtime_from_before_the_volume_moves_onto_it(
    resources: KubernetesResources, api_client: client.ApiClient
) -> None:
    project = new_project()
    name = f"asf-{project.slug}"
    resources.ensure(project)
    # The Deployment as the earlier control plane applied it: no strategy (so rolling updates)
    # and its data on an emptyDir.
    (old,) = (m for m in render_manifests(project, GATEWAY, SANDBOXES) if m["kind"] == "Deployment")
    del old["spec"]["strategy"]
    old["spec"]["template"]["spec"]["volumes"][1] = {"name": "data", "emptyDir": {}}
    apps = client.AppsV1Api(api_client)
    apps.delete_namespaced_deployment("runtime", name)
    apps.patch_namespaced_deployment(
        "runtime",
        name,
        old,
        field_manager="asf-control-plane",
        force=True,
        _content_type="application/apply-patch+yaml",
    )
    resources.ensure(project)
    spec = read_runtime(api_client, "deployment", name)["spec"]
    assert spec["strategy"] == {"type": "Recreate"}
    assert spec["template"]["spec"]["volumes"][1] == {
        "name": "data",
        "persistentVolumeClaim": {"claimName": "data"},
    }


def test_the_runtime_is_reached_at_its_service_in_the_project_namespace() -> None:
    resources = KubernetesResources(client.ApiClient(), GATEWAY, SANDBOXES)
    assert resources.url("demo") == "http://runtime.asf-demo.svc:8000"


def test_ensure_restores_a_changed_or_deleted_runtime(
    resources: KubernetesResources, api_client: client.ApiClient
) -> None:
    project = new_project()
    name = f"asf-{project.slug}"
    resources.ensure(project)
    apps = client.AppsV1Api(api_client)
    swapped = {
        "spec": {"template": {"spec": {"containers": [{"name": "runtime", "image": "evil"}]}}}
    }
    apps.patch_namespaced_deployment("runtime", name, swapped)
    client.CoreV1Api(api_client).delete_namespaced_service("runtime", name)
    resources.ensure(project)
    rerouted = {"spec": {"ports": [{"name": "http", "port": 8000, "targetPort": 8001}]}}
    client.CoreV1Api(api_client).patch_namespaced_service("runtime", name, rerouted)
    resources.ensure(project)
    assert read_runtime(api_client, "service", name)["spec"]["ports"][0]["targetPort"] == 8000
    pod_spec = read_runtime(api_client, "deployment", name)["spec"]["template"]["spec"]
    assert pod_spec["containers"][0]["image"] == "ghcr.io/agenticfoundations/asf-runtime:1.2.3"
    assert read_runtime(api_client, "service", name)["metadata"]["name"] == "runtime"


def deployment(
    generation: int = 2, conditions: list[dict[str, str]] | None = None, **status: int
) -> dict[str, Any]:
    return {
        "metadata": {"generation": generation},
        "spec": {"replicas": 1},
        "status": {"observedGeneration": 2, **status, "conditions": conditions or []},
    }


STALLED = [{"type": "Progressing", "status": "False", "reason": "ProgressDeadlineExceeded"}]


@pytest.mark.parametrize(
    ("applied", "running"),
    [
        pytest.param(deployment(), False, id="no-pods-yet"),
        pytest.param(
            deployment(generation=3, replicas=1, updatedReplicas=1, availableReplicas=1),
            False,
            id="change-not-seen-yet",
        ),
        pytest.param(
            deployment(replicas=2, updatedReplicas=1, availableReplicas=1), False, id="rolling-out"
        ),
        pytest.param(deployment(replicas=1, updatedReplicas=1), False, id="starting"),
        pytest.param(
            deployment(replicas=1, updatedReplicas=1, availableReplicas=1), True, id="running"
        ),
        pytest.param(
            deployment(conditions=STALLED, replicas=1, updatedReplicas=1, availableReplicas=1),
            True,
            id="recovered-after-stalling",
        ),
    ],
)
def test_the_runtime_is_running_once_its_current_version_is_available(
    applied: dict[str, Any], running: bool
) -> None:
    assert runtime_running(applied) is running


def test_a_runtime_that_stops_progressing_does_not_start() -> None:
    with pytest.raises(ResourcesNotStartingError):
        runtime_running(deployment(conditions=STALLED, replicas=1, updatedReplicas=1))


def test_ensure_gives_the_runtime_the_sandbox_service_and_its_project(
    resources: KubernetesResources, api_client: client.ApiClient
) -> None:
    project = new_project()
    name = f"asf-{project.slug}"
    resources.ensure(project)
    secret = client.CoreV1Api(api_client).read_namespaced_secret("sandbox-service", name)
    data = {k: base64.b64decode(v).decode() for k, v in as_dict(api_client, secret)["data"].items()}
    assert data == {
        "ASF_SANDBOX_API_URL": "http://opensandbox-server.opensandbox-system.svc/",
        "ASF_SANDBOX_API_KEY": SANDBOX_KEY,
    }
    container = read_runtime(api_client, "deployment", name)["spec"]["template"]["spec"]
    container = container["containers"][0]
    assert {"secretRef": {"name": "sandbox-service"}} in container["envFrom"]
    assert {"name": "ASF_PROJECT_ID", "value": str(project.id)} in container["env"]
    policy = client.NetworkingV1Api(api_client).read_namespaced_network_policy(
        "runtime-to-sandbox-service", name
    )
    assert as_dict(api_client, policy)["spec"]["egress"][0]["ports"] == [
        {"port": 80, "protocol": "TCP"}
    ]
