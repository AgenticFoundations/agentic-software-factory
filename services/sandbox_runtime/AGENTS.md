# sandbox_runtime

Helper that runs inside the sandbox container (`python -m asf_sandbox_runtime`): one action as JSON on stdin (`asf_tool_registry`), one `HelperReply` on stdout. The control plane calls it via exec (Kubernetes) or `docker exec -i`.

- Every path must resolve (symlinks included) inside the workspace; otherwise `outside_workspace`.
- Commands run in their own process group; on timeout the whole group is killed.
- Installed in its own venv (`/opt/asf`) so it never mixes with the project's packages. Image: `infrastructure/docker/sandbox.Dockerfile` (`make sandbox-image`).
- Never run destructive tests (fork bombs, fill-disk) on the host; only inside a limited container.
