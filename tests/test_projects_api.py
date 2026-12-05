"""Project and sandbox endpoints with a fake cluster, plus the Kubernetes objects we create."""

from typing import Any

import pytest
from asf_control_plane.cluster import SandboxInfo
from asf_control_plane.cluster.cluster import (
    ClusterError,
    ClusterUnavailable,
    ProjectExists,
    ProjectNotFound,
    SandboxLimitReached,
    _translate,
)
from asf_control_plane.cluster.manifests import project_manifests, sandbox_manifest
from asf_control_plane.dependencies import get_cluster, get_role_model_factory
from asf_control_plane.main import create_app
from fastapi.testclient import TestClient
from kubernetes import client
from pydantic_ai.models.test import TestModel
from urllib3.exceptions import ProtocolError

API = "/api/v1/projects"


class FakeCluster:
    def __init__(self, error: ClusterError | None = None) -> None:
        self.error = error
        self.calls: list[tuple[Any, ...]] = []

    def _record(self, *call: Any) -> None:
        self.calls.append(call)
        if self.error:
            raise self.error

    def create_project(self, project_id: str, max_sandboxes: int) -> None:
        self._record("create_project", project_id, max_sandboxes)

    def delete_project(self, project_id: str) -> None:
        self._record("delete_project", project_id)

    def create_sandbox(self, project_id: str) -> SandboxInfo:
        self._record("create_sandbox", project_id)
        return SandboxInfo("sandbox-abc12", "Running")

    def list_sandboxes(self, project_id: str) -> list[SandboxInfo]:
        self._record("list_sandboxes", project_id)
        return [SandboxInfo("sandbox-abc12", "Running")]

    def delete_sandbox(self, project_id: str, name: str) -> None:
        self._record("delete_sandbox", project_id, name)


def api(cluster: FakeCluster) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_cluster] = lambda: cluster
    app.dependency_overrides[get_role_model_factory] = lambda: lambda _role: TestModel()
    return TestClient(app)


def test_project_and_sandbox_lifecycle() -> None:
    cluster = FakeCluster()
    http = api(cluster)

    created = http.post(API, json={"project_id": "demo", "max_sandboxes": 2})
    assert created.status_code == 201
    assert created.json() == {"project_id": "demo", "namespace": "asf-demo", "max_sandboxes": 2}

    sandbox = http.post(f"{API}/demo/sandboxes")
    assert sandbox.status_code == 201
    assert sandbox.json() == {"name": "sandbox-abc12", "phase": "Running"}
    assert http.get(f"{API}/demo/sandboxes").json() == {"sandboxes": [sandbox.json()]}
    assert http.delete(f"{API}/demo/sandboxes/sandbox-abc12").status_code == 204
    assert http.delete(f"{API}/demo").status_code == 204

    assert [call[0] for call in cluster.calls] == [
        "create_project",
        "create_sandbox",
        "list_sandboxes",
        "delete_sandbox",
        "delete_project",
    ]


@pytest.mark.parametrize("project_id", ["Demo", "-demo", "a_b", "x" * 41, ""])
def test_invalid_project_ids_are_rejected(project_id: str) -> None:
    cluster = FakeCluster()
    assert api(cluster).post(API, json={"project_id": project_id}).status_code == 422
    assert api(cluster).get(f"{API}/Bad_Id/sandboxes").status_code == 422
    assert cluster.calls == []


@pytest.mark.parametrize(
    ("error", "status"),
    [
        (ProjectNotFound(), 404),
        (ProjectExists(), 409),
        (SandboxLimitReached(), 409),
        (ClusterUnavailable(), 503),
        (ClusterError(), 502),
    ],
)
def test_cluster_errors_map_to_statuses(error: ClusterError, status: int) -> None:
    response = api(FakeCluster(error)).post(f"{API}/demo/sandboxes")
    assert response.status_code == status
    assert response.json() == {"detail": error.message}


def test_kubernetes_failures_translate_without_leaking_details() -> None:
    quota = client.ApiException(status=403)
    quota.body = '{"message": "pods is forbidden: exceeded quota: project-quota"}'
    assert isinstance(_translate(quota, ProjectNotFound), SandboxLimitReached)
    assert isinstance(_translate(client.ApiException(status=404), ProjectNotFound), ProjectNotFound)
    assert isinstance(
        _translate(ProtocolError("connection refused"), ProjectNotFound), ClusterUnavailable
    )
    assert type(_translate(client.ApiException(status=500), ProjectNotFound)) is ClusterError


def test_project_namespace_is_locked_down() -> None:
    by_kind = {m["kind"]: m for m in project_manifests("demo", max_sandboxes=3)}
    namespace = by_kind["Namespace"]["metadata"]
    assert namespace["name"] == "asf-demo"
    assert namespace["labels"]["pod-security.kubernetes.io/enforce"] == "restricted"
    assert by_kind["ResourceQuota"]["spec"]["hard"]["pods"] == "3"
    policy = by_kind["NetworkPolicy"]["spec"]
    assert policy == {"podSelector": {}, "policyTypes": ["Ingress", "Egress"]}  # deny all
    rules = by_kind["Role"]["rules"]
    assert {r["resources"][0] for r in rules} == {"pods", "pods/exec"}  # nothing else


def test_sandbox_pod_is_hardened() -> None:
    pod = sandbox_manifest("demo", "asf-sandbox:dev")
    spec = pod["spec"]
    container = spec["containers"][0]["securityContext"]
    assert pod["metadata"]["labels"]["asf/role"] == "sandbox"
    assert spec["automountServiceAccountToken"] is False
    assert spec["securityContext"]["runAsNonRoot"] is True
    assert container == {
        "allowPrivilegeEscalation": False,
        "readOnlyRootFilesystem": True,
        "capabilities": {"drop": ["ALL"]},
    }
