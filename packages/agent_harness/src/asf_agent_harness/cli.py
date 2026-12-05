"""`asf-agent "<task>"`: run the coding agent against a project's sandbox and show each step.

POC entry point: runs on your machine, reaches the model gateway directly (like ping-model)
and the sandbox via Kubernetes exec as the project's runtime service account.
"""

import argparse
import os
import sys
from pathlib import Path

from asf_model_client import build_model, load_config
from asf_sandbox_client import SandboxClient, SandboxError
from asf_sandbox_client.kubernetes_exec import KubernetesExec, find_sandbox
from asf_tool_registry import WriteFileRequest
from dotenv import dotenv_values
from pydantic import BaseModel
from pydantic_ai import UsageLimits

from asf_agent_harness.agent import build_agent

PREVIEW_CHARS = 300


def say(text: str) -> None:
    sys.stdout.write(text + "\n")


def preview(text: str) -> str:
    text = text.strip()
    return text if len(text) <= PREVIEW_CHARS else text[:PREVIEW_CHARS] + " …"


def print_step(name: str, request: BaseModel, outcome: BaseModel | SandboxError) -> None:
    arguments = request.model_dump(exclude={"op", "content"}, exclude_defaults=True)
    say(f"\n→ {name} {arguments}")
    if isinstance(outcome, SandboxError):
        say(f"  ✗ {outcome.code}: {outcome.message}")
        return
    data = outcome.model_dump()
    if "exit_code" in data:
        say(f"  exit {data['exit_code']}{' (timed out)' if data['timed_out'] else ''}")
        for stream in ("stdout", "stderr"):
            if data[stream].strip():
                say("  " + preview(data[stream]).replace("\n", "\n  "))
    else:
        say("  " + preview(str(data)))


def seed(sandbox: SandboxClient, folder: Path) -> None:
    """Write a local folder's files into the sandbox workspace (runtime side, via write_file)."""
    for path in sorted(folder.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts:
            relative = path.relative_to(folder).as_posix()
            sandbox.execute(WriteFileRequest(path=relative, content=path.read_text()))
            say(f"seeded {relative}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="asf-agent", description=__doc__)
    parser.add_argument("task", help="What the agent should do, in plain words.")
    parser.add_argument("--project", default="demo", help="Project id (created via the API).")
    parser.add_argument("--sandbox", help="Sandbox name. Default: the first running one.")
    parser.add_argument("--seed", type=Path, help="Copy this folder into the sandbox first.")
    parser.add_argument("--context", default="k3d-asf", help="kubeconfig context.")
    parser.add_argument("--role", default="coder", help="Model role from config/asf.yaml.")
    parser.add_argument("--max-steps", type=int, default=40, help="Max model requests.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    for key, value in dotenv_values(".env").items():
        if key.startswith("ASF_") and value is not None:
            os.environ.setdefault(key, value)
    config = load_config(os.environ.get("ASF_CONFIG_PATH", "config/asf.yaml"))
    namespace = f"asf-{args.project}"
    pod = args.sandbox or find_sandbox(namespace, context=args.context)
    sandbox = SandboxClient(KubernetesExec(namespace, pod, context=args.context))
    if args.seed:
        seed(sandbox, args.seed)
    agent = build_agent(build_model(config, args.role), sandbox, observe=print_step)

    say(
        f"Task: {args.task}\nModel: {config.model_alias_for(args.role)}\nSandbox: {namespace}/{pod}"
    )
    result = agent.run_sync(args.task, usage_limits=UsageLimits(request_limit=args.max_steps))
    usage = result.usage
    say(f"\n=== Done ===\n{result.output}")
    say(
        f"\n({usage.requests} model requests, {usage.input_tokens} in / "
        f"{usage.output_tokens} out tokens)"
    )
