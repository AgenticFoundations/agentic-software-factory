"""Transport: Kubernetes exec into a sandbox pod (official `kubernetes` client).

Acts as the project's runtime service account (impersonation), so RBAC limits it to its own
namespace even when the caller's kubeconfig is an admin's.
"""

import time
from typing import Protocol

from kubernetes import client, config
from kubernetes.stream import stream

from asf_sandbox_client.client import SandboxError

HELPER = ["/opt/asf/bin/python", "-m", "asf_sandbox_runtime"]


def runtime_api(
    namespace: str, context: str | None, service_account: str | None
) -> client.CoreV1Api:
    """API client acting as the namespace's runtime service account (RBAC applies)."""
    configuration = client.Configuration()
    config.load_kube_config(context=context, client_configuration=configuration)
    api_client = client.ApiClient(configuration)
    if service_account:
        user = f"system:serviceaccount:{namespace}:{service_account}"
        api_client.set_default_header("Impersonate-User", user)
    return client.CoreV1Api(api_client)


def find_sandbox(
    namespace: str, *, context: str | None = None, service_account: str | None = "runtime"
) -> str:
    """Name of the first running sandbox in the namespace (created by the control plane)."""
    api = runtime_api(namespace, context, service_account)
    try:
        pods = api.list_namespaced_pod(namespace, label_selector="asf/role=sandbox")
    except client.ApiException as exc:
        raise SandboxError("exec_failed", f"{exc.status} {exc.reason}") from exc
    running = sorted(
        pod.metadata.name
        for pod in pods.items
        if pod.metadata and pod.metadata.name and pod.status and pod.status.phase == "Running"
    )
    if not running:
        raise SandboxError("no_sandbox", f"no running sandbox in {namespace}")
    return running[0]


class ExecStream(Protocol):
    def write_stdin(self, data: str) -> None: ...
    def is_open(self) -> bool: ...
    def update(self, timeout: float) -> None: ...
    def read_stdout(self) -> str: ...
    def read_stderr(self) -> str: ...
    def close(self) -> None: ...


class KubernetesExec:
    """Callable transport: `KubernetesExec(...)(json_line) -> helper output`."""

    def __init__(
        self,
        namespace: str,
        pod: str,
        *,
        context: str | None = None,
        service_account: str | None = "runtime",
        deadline_seconds: float = 1900,  # above the longest command timeout
    ) -> None:
        self._api = runtime_api(namespace, context, service_account)
        self._namespace = namespace
        self._pod = pod
        self._deadline_seconds = deadline_seconds

    def __call__(self, line: str) -> str:
        try:
            ws = stream(
                self._api.connect_get_namespaced_pod_exec,
                self._pod,
                self._namespace,
                command=HELPER,
                stdin=True,
                stdout=True,
                stderr=True,
                tty=False,
                _preload_content=False,
            )
        except client.ApiException as exc:
            raise SandboxError("exec_failed", f"{exc.status} {exc.reason}") from exc
        return self._exchange(ws, line)

    def _exchange(self, ws: ExecStream, line: str) -> str:
        stdout: list[str] = []
        stderr: list[str] = []
        deadline = time.monotonic() + self._deadline_seconds
        try:
            ws.write_stdin(line + "\n")  # the helper reads exactly one line
            while ws.is_open() and time.monotonic() < deadline:
                ws.update(timeout=1)
                stdout.append(ws.read_stdout())
                stderr.append(ws.read_stderr())
        finally:
            ws.close()
        if not "".join(stdout):
            raise SandboxError("exec_failed", "".join(stderr)[:500] or "no output from helper")
        return "".join(stdout)
