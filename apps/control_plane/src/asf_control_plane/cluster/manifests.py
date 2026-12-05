"""Kubernetes objects for a project namespace and its sandboxes, as plain dicts.

One project = one namespace: Pod Security `restricted`, deny-all network, a pod quota
(`max_sandboxes`), a `runtime` service account that may exec only in
this namespace, and a workspace volume that outlives sandbox pods.
"""

from typing import Any

Manifest = dict[str, Any]

MANAGED_BY = {"app.kubernetes.io/managed-by": "asf"}
SANDBOX_ROLE = {"asf/role": "sandbox"}
RUNTIME_ACCOUNT = "runtime"
WORKSPACE_CLAIM = "workspace"


def namespace_name(project_id: str) -> str:
    return f"asf-{project_id}"


def project_labels(project_id: str) -> dict[str, str]:
    return {**MANAGED_BY, "asf/project": project_id}


def project_manifests(project_id: str, max_sandboxes: int) -> list[Manifest]:
    """Everything a new project namespace needs, in creation order."""
    labels = project_labels(project_id)
    namespace = namespace_name(project_id)

    def meta(name: str) -> dict[str, Any]:
        return {"name": name, "namespace": namespace, "labels": labels}

    return [
        {
            "apiVersion": "v1",
            "kind": "Namespace",
            "metadata": {
                "name": namespace,
                "labels": {**labels, "pod-security.kubernetes.io/enforce": "restricted"},
            },
        },
        {
            "apiVersion": "v1",
            "kind": "ResourceQuota",
            "metadata": meta("project-quota"),
            # Counts every pod. When the runtime pod arrives (ASF-18), scope this quota to
            # sandboxes (e.g. a sandbox PriorityClass) so the runtime doesn't use a slot.
            "spec": {"hard": {"pods": str(max_sandboxes)}},
        },
        {
            "apiVersion": "networking.k8s.io/v1",
            "kind": "NetworkPolicy",
            "metadata": meta("deny-all"),
            "spec": {"podSelector": {}, "policyTypes": ["Ingress", "Egress"]},
        },
        {"apiVersion": "v1", "kind": "ServiceAccount", "metadata": meta(RUNTIME_ACCOUNT)},
        {
            "apiVersion": "rbac.authorization.k8s.io/v1",
            "kind": "Role",
            "metadata": meta("runtime-sandbox-access"),
            "rules": [
                {"apiGroups": [""], "resources": ["pods"], "verbs": ["get", "list"]},
                {"apiGroups": [""], "resources": ["pods/exec"], "verbs": ["create", "get"]},
            ],
        },
        {
            "apiVersion": "rbac.authorization.k8s.io/v1",
            "kind": "RoleBinding",
            "metadata": meta("runtime-sandbox-access"),
            "subjects": [
                {"kind": "ServiceAccount", "name": RUNTIME_ACCOUNT, "namespace": namespace}
            ],
            "roleRef": {
                "apiGroup": "rbac.authorization.k8s.io",
                "kind": "Role",
                "name": "runtime-sandbox-access",
            },
        },
        {
            "apiVersion": "v1",
            "kind": "PersistentVolumeClaim",
            "metadata": meta(WORKSPACE_CLAIM),
            "spec": {
                "accessModes": ["ReadWriteOnce"],
                "resources": {"requests": {"storage": "1Gi"}},
            },
        },
    ]


def sandbox_manifest(project_id: str, image: str) -> Manifest:
    """A hardened sandbox pod; Kubernetes picks the name (`sandbox-xxxxx`)."""
    return {
        "apiVersion": "v1",
        "kind": "Pod",
        "metadata": {
            "generateName": "sandbox-",
            "labels": {**project_labels(project_id), **SANDBOX_ROLE},
        },
        "spec": {
            "automountServiceAccountToken": False,
            "enableServiceLinks": False,
            "securityContext": {
                "runAsNonRoot": True,
                "runAsUser": 1000,
                "runAsGroup": 1000,
                "fsGroup": 1000,
                "seccompProfile": {"type": "RuntimeDefault"},
            },
            "containers": [
                {
                    "name": "sandbox",
                    "image": image,
                    "imagePullPolicy": "IfNotPresent",
                    "env": [{"name": "HOME", "value": "/tmp"}],  # root filesystem is read-only
                    "securityContext": {
                        "allowPrivilegeEscalation": False,
                        "readOnlyRootFilesystem": True,
                        "capabilities": {"drop": ["ALL"]},
                    },
                    "resources": {"limits": {"cpu": "2", "memory": "2Gi"}},
                    "volumeMounts": [
                        {"name": "workspace", "mountPath": "/workspace"},
                        {"name": "tmp", "mountPath": "/tmp"},
                    ],
                }
            ],
            "volumes": [
                {"name": "workspace", "persistentVolumeClaim": {"claimName": WORKSPACE_CLAIM}},
                {"name": "tmp", "emptyDir": {}},
            ],
        },
    }
