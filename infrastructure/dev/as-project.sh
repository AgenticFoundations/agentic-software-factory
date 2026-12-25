#!/usr/bin/env bash
# Runs the given command (the project runtime on the host) as the runtime of the local project
# whose slug is ASF_DEV_PROJECT: it serves that project's agents, uses its sandboxes, and follows the
# agent and settings changes the control plane makes in the cluster. Without ASF_DEV_PROJECT it runs as no
# project, with no agents.
set -euo pipefail

if [[ -n "${ASF_DEV_PROJECT:-}" ]]; then
  # Required: an empty context would be kubectl's current one, which may be a deployed cluster.
  context="${ASF_KUBE_CONTEXT:?Set ASF_KUBE_CONTEXT in .env to the dev cluster.}"
  kube=(kubectl --context "$context" --namespace "asf-$ASF_DEV_PROJECT" --request-timeout=5s)
  if ! ASF_PROJECT_ID=$("${kube[@]}" get deployment runtime \
    -o 'jsonpath={.spec.template.spec.containers[0].env[?(@.name=="ASF_PROJECT_ID")].value}') ||
    [[ -z "$ASF_PROJECT_ID" ]]; then
    echo "Couldn't read the project $ASF_DEV_PROJECT from $context: check ASF_DEV_PROJECT in .env and that the cluster runs." >&2
    exit 1
  fi
  mkdir -p "$ASF_DATA_PATH"
  export ASF_PROJECT_ID ASF_AGENTS_PATH="$ASF_DATA_PATH/agents.yaml"
  export ASF_PROJECT_SETTINGS_PATH="$ASF_DATA_PATH/project.yaml"

  copy_config() {
    # A failed or empty read keeps the last good copy, which is replaced in one step: the runtime
    # reads the files on every request.
    local name file
    for name in agents project; do
      file="$ASF_DATA_PATH/$name.yaml"
      "${kube[@]}" get configmap runtime-config -o "jsonpath={.data.$name\.yaml}" >"$file.new" &&
        [[ -s "$file.new" ]] &&
        mv "$file.new" "$file"
    done
  }
  copy_config
  # The control plane rewrites the ConfigMap when agents or settings change. While the cluster is
  # away, the runtime keeps the last copy and the errors stay quiet.
  while sleep 2; do copy_config 2>/dev/null || true; done &
  copying=$!
  trap 'kill "$copying"' EXIT
fi

"$@"
