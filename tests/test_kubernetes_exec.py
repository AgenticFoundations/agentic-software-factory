"""Sandbox isolation tests against a real cluster.

Run: `make cluster-up`, then
`ASF_K8S_CONTEXT=k3d-asf uv run pytest tests/test_kubernetes_exec.py --no-cov`.
Creates a throwaway project through the control plane's `Cluster` and deletes it afterwards.
Skipped when ASF_K8S_CONTEXT isn't set (e.g. in CI for now).
"""

import os
from collections.abc import Iterator

import pytest
from asf_control_plane.cluster import Cluster, ClusterSettings
from asf_control_plane.cluster.cluster import SandboxLimitReachedError
from asf_sandbox_client import SandboxClient, SandboxError
from asf_sandbox_client.kubernetes_exec import KubernetesExec, find_sandbox
from asf_tool_registry import ReadFileRequest, RunCommandRequest, WriteFileRequest

CONTEXT = os.environ.get("ASF_K8S_CONTEXT")
PROJECT = "it-test"
NAMESPACE = f"asf-{PROJECT}"
pytestmark = pytest.mark.skipif(not CONTEXT, reason="needs a cluster (ASF_K8S_CONTEXT)")


@pytest.fixture(scope="module")
def sandbox() -> Iterator[SandboxClient]:
    cluster = Cluster.connect(ClusterSettings(context=CONTEXT or ""))
    cluster.create_project(PROJECT, max_sandboxes=1)
    try:
        cluster.create_sandbox(PROJECT)
        with pytest.raises(SandboxLimitReachedError):
            cluster.create_sandbox(PROJECT)
        pod = find_sandbox(NAMESPACE, context=CONTEXT)
        yield SandboxClient(KubernetesExec(NAMESPACE, pod, context=CONTEXT))
    finally:
        cluster.delete_project(PROJECT)


def test_write_read_and_run_in_the_sandbox(sandbox: SandboxClient) -> None:
    sandbox.execute(WriteFileRequest(path="tmp/probe.txt", content="hello"))
    assert sandbox.execute(ReadFileRequest(path="tmp/probe.txt")).model_dump()["content"] == "hello"
    result = sandbox.execute(RunCommandRequest(command="whoami && rm -r tmp")).model_dump()
    assert result["stdout"] == "sandbox\n"


def test_sandbox_has_no_network(sandbox: SandboxClient) -> None:
    probe = (
        "python -c \"import socket; socket.create_connection(('1.1.1.1', 443), timeout=3)\""
        " 2>/dev/null && echo OPEN || echo BLOCKED"
    )
    result = sandbox.execute(RunCommandRequest(command=probe)).model_dump()
    assert result["stdout"].strip() == "BLOCKED"


@pytest.mark.usefixtures("sandbox")
def test_runtime_account_cannot_reach_other_namespaces() -> None:
    # kube-system has no runtime Role binding for this account, so exec is forbidden.
    with pytest.raises(SandboxError) as exc:
        SandboxClient(KubernetesExec("kube-system", "any", context=CONTEXT)).execute(
            RunCommandRequest(command="true")
        )
    assert exc.value.code == "exec_failed"
