"""`Cluster` (control plane) and `KubernetesExec` (runtime) against fake Kubernetes APIs."""

from pathlib import Path
from unittest.mock import MagicMock

import pytest
from asf_agent_harness.cli import seed
from asf_control_plane.cluster import Cluster, ClusterSettings, SandboxInfo
from asf_control_plane.cluster import cluster as cluster_module
from asf_control_plane.cluster.cluster import (
    ClusterError,
    ProjectExistsError,
    ProjectNotFoundError,
    SandboxLimitReachedError,
    SandboxNotFoundError,
    SandboxNotReadyError,
)
from asf_sandbox_client import SandboxError
from asf_sandbox_client import kubernetes_exec as exec_module
from kubernetes import client, utils


def pod(
    name: str, phase: str = "Running", ready: bool = True, role: str = "sandbox"
) -> client.V1Pod:
    return client.V1Pod(
        metadata=client.V1ObjectMeta(name=name, labels={"asf/role": role}),
        status=client.V1PodStatus(
            phase=phase,
            container_statuses=[
                client.V1ContainerStatus(
                    name="sandbox", ready=ready, image="i", image_id="", restart_count=0
                )
            ],
        ),
    )


def api_error(status: int, body: str = "") -> client.ApiException:
    exc = client.ApiException(status=status)
    exc.body = body
    return exc


@pytest.fixture
def core(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    fake = MagicMock()
    monkeypatch.setattr(cluster_module.client, "CoreV1Api", lambda _api_client: fake)
    return fake


def make_cluster(ready_seconds: float = 5) -> Cluster:
    settings = ClusterSettings(sandbox_ready_seconds=ready_seconds)
    return Cluster(client.ApiClient(client.Configuration()), settings)


# --- Cluster ------------------------------------------------------------------------------


@pytest.mark.usefixtures("core")
def test_create_project_creates_every_object(monkeypatch: pytest.MonkeyPatch) -> None:
    created: list[str] = []
    monkeypatch.setattr(utils, "create_from_dict", lambda _api, m: created.append(m["kind"]))
    make_cluster().create_project("demo", max_sandboxes=1)
    assert created == [
        "Namespace",
        "ResourceQuota",
        "NetworkPolicy",
        "ServiceAccount",
        "Role",
        "RoleBinding",
        "PersistentVolumeClaim",
    ]


@pytest.mark.parametrize(("status", "error"), [(409, ProjectExistsError), (500, ClusterError)])
@pytest.mark.usefixtures("core")
def test_create_project_failures(monkeypatch: pytest.MonkeyPatch, status: int, error: type) -> None:
    def fail(_api: object, _manifest: object) -> None:
        raise utils.FailToCreateError([api_error(status)])

    monkeypatch.setattr(utils, "create_from_dict", fail)
    with pytest.raises(error):
        make_cluster().create_project("demo", max_sandboxes=1)


def test_create_sandbox_waits_until_running(core: MagicMock) -> None:
    core.create_namespaced_pod.return_value = pod("sandbox-x1", phase="Pending")
    core.read_namespaced_pod.side_effect = [pod("sandbox-x1", ready=False), pod("sandbox-x1")]
    assert make_cluster().create_sandbox("demo") == SandboxInfo("sandbox-x1", "Running")
    namespace, manifest = core.create_namespaced_pod.call_args.args
    assert namespace == "asf-demo"
    assert manifest["metadata"]["generateName"] == "sandbox-"


def test_create_sandbox_errors(core: MagicMock) -> None:
    core.create_namespaced_pod.side_effect = api_error(403, "exceeded quota: project-quota")
    with pytest.raises(SandboxLimitReachedError):
        make_cluster().create_sandbox("demo")

    core.create_namespaced_pod.side_effect = None
    core.create_namespaced_pod.return_value = pod("sandbox-x1")
    core.read_namespaced_pod.return_value = pod("sandbox-x1", phase="Pending", ready=False)
    with pytest.raises(SandboxNotReadyError):
        make_cluster(ready_seconds=0).create_sandbox("demo")


def test_unknown_project_is_not_found(core: MagicMock) -> None:
    core.read_namespace.side_effect = api_error(404)
    for call in (
        lambda c: c.create_sandbox("nope"),
        lambda c: c.list_sandboxes("nope"),
        lambda c: c.delete_sandbox("nope", "sandbox-x1"),
    ):
        with pytest.raises(ProjectNotFoundError):
            call(make_cluster())


def test_list_and_delete_sandboxes(core: MagicMock) -> None:
    core.list_namespaced_pod.return_value = client.V1PodList(
        items=[pod("sandbox-b"), pod("sandbox-a")]
    )
    assert [s.name for s in make_cluster().list_sandboxes("demo")] == ["sandbox-a", "sandbox-b"]
    assert core.list_namespaced_pod.call_args.kwargs["label_selector"] == "asf/role=sandbox"

    core.read_namespaced_pod.return_value = pod("sandbox-a")
    make_cluster().delete_sandbox("demo", "sandbox-a")
    core.delete_namespaced_pod.assert_called_once_with("sandbox-a", "asf-demo")


def test_delete_sandbox_refuses_non_sandbox_pods(core: MagicMock) -> None:
    core.read_namespaced_pod.return_value = pod("runtime-0", role="runtime")
    with pytest.raises(SandboxNotFoundError):
        make_cluster().delete_sandbox("demo", "runtime-0")
    core.delete_namespaced_pod.assert_not_called()


def test_delete_project_deletes_namespace(core: MagicMock) -> None:
    make_cluster().delete_project("demo")
    core.delete_namespace.assert_called_once_with("asf-demo")
    core.delete_namespace.side_effect = api_error(404)
    with pytest.raises(ProjectNotFoundError):
        make_cluster().delete_project("demo")


# --- KubernetesExec (runtime side) --------------------------------------------------------


class FakeWebSocket:
    def __init__(self, stdout: str, stderr: str = "") -> None:
        self.sent: list[str] = []
        self._out, self._err, self._open = stdout, stderr, True

    def write_stdin(self, data: str) -> None:
        self.sent.append(data)

    def is_open(self) -> bool:
        return self._open

    def update(self, timeout: float) -> None:
        self.waited = timeout
        self._open = False

    def read_stdout(self) -> str:
        return self._out

    def read_stderr(self) -> str:
        return self._err

    def close(self) -> None:
        self._open = False


@pytest.fixture
def runtime_api(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    fake = MagicMock()
    monkeypatch.setattr(exec_module, "runtime_api", lambda *_args: fake)
    return fake


@pytest.mark.usefixtures("runtime_api")
def test_exec_sends_one_line_and_returns_output(monkeypatch: pytest.MonkeyPatch) -> None:
    ws = FakeWebSocket('{"result": {}}')
    monkeypatch.setattr(exec_module, "stream", lambda *_a, **_k: ws)
    assert exec_module.KubernetesExec("asf-demo", "sandbox-x1")('{"op":"list"}') == '{"result": {}}'
    assert ws.sent == ['{"op":"list"}\n']


@pytest.mark.usefixtures("runtime_api")
def test_exec_failures(monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*_a: object, **_k: object) -> None:
        raise client.ApiException(status=403, reason="Forbidden")

    monkeypatch.setattr(exec_module, "stream", forbidden)
    with pytest.raises(SandboxError, match="403 Forbidden"):
        exec_module.KubernetesExec("kube-system", "x")("{}")

    monkeypatch.setattr(exec_module, "stream", lambda *_a, **_k: FakeWebSocket("", "boom"))
    with pytest.raises(SandboxError, match="boom"):
        exec_module.KubernetesExec("asf-demo", "x")("{}")


def test_find_sandbox_picks_first_running(runtime_api: MagicMock) -> None:
    runtime_api.list_namespaced_pod.return_value = client.V1PodList(
        items=[pod("sandbox-b"), pod("sandbox-a"), pod("sandbox-0", phase="Pending")]
    )
    assert exec_module.find_sandbox("asf-demo") == "sandbox-a"

    runtime_api.list_namespaced_pod.return_value = client.V1PodList(items=[])
    with pytest.raises(SandboxError, match="no running sandbox"):
        exec_module.find_sandbox("asf-demo")


# --- CLI seeding ------------------------------------------------------------------------


def test_seed_writes_files_through_the_sandbox(tmp_path: Path) -> None:
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "a.py").write_text("x = 1\n")
    (tmp_path / "__pycache__").mkdir()
    (tmp_path / "__pycache__" / "a.pyc").write_text("junk")
    sandbox = MagicMock()
    seed(sandbox, tmp_path)
    (request,) = [call.args[0] for call in sandbox.execute.call_args_list]
    assert (request.path, request.content) == ("pkg/a.py", "x = 1\n")
