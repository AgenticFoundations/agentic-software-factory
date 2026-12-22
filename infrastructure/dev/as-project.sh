#!/usr/bin/env bash
# Runs the given command (the project runtime on the host) as the runtime of the local project
# whose slug is ASF_DEV_PROJECT: it serves that project's agents, uses its sandboxes, and follows the
# agent changes the control plane makes in the cluster. Without ASF_DEV_PROJECT it runs as no
# project, with no agents.
set -euo pipefail

if [[ -n "${ASF_DEV_PROJECT:-}" ]]; then
  kube=(kubectl --context "$ASF_KUBE_CONTEXT" --namespace "asf-$ASF_DEV_PROJECT")
  if ! ASF_PROJECT_ID=$("${kube[@]}" get deployment runtime \
    -o 'jsonpath={.spec.template.spec.containers[0].env[?(@.name=="ASF_PROJECT_ID")].value}'); then
    echo "No project with the slug $ASF_DEV_PROJECT in the cluster: set ASF_DEV_PROJECT in .env." >&2
    exit 1
  fi
  definitions="$ASF_DATA_PATH/agents"
  mkdir -p "$definitions"
  export ASF_PROJECT_ID
  export ASF_AGENTS_PATH="$definitions/agents.yaml"
  export ASF_PERMISSION_POLICIES_PATH="$definitions/policies.yaml"

  copy_definitions() {
    for file in agents.yaml policies.yaml; do
      "${kube[@]}" get configmap agents -o "jsonpath={.data.${file//./\\.}}" >"$definitions/$file.new"
      # Replaced in one step: the runtime reads the file on every request.
      mv "$definitions/$file.new" "$definitions/$file"
    done
  }
  copy_definitions
  # The control plane rewrites the ConfigMap when agents are added or removed.
  while sleep 2; do copy_definitions || true; done &
fi

exec "$@"
