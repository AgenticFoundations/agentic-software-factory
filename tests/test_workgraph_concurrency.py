import asyncio
import json
import os
import shutil
import time
from pathlib import Path

import structlog

BD_BIN = shutil.which("bd") or "bd"
BD_ENV = {**os.environ}
log = structlog.stdlib.get_logger(__name__)


async def _bd_async(args: list[str], cwd: Path, password: str) -> tuple[int, str, str, float]:
    start = time.monotonic()
    proc = await asyncio.create_subprocess_exec(
        BD_BIN,
        *args,
        cwd=str(cwd),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env={**BD_ENV, "BEADS_DOLT_PASSWORD": password},
    )
    stdout, stderr = await proc.communicate()
    duration = time.monotonic() - start
    return proc.returncode or 0, stdout.decode(), stderr.decode(), duration


async def _create_issues(workspace: Path, password: str, count: int = 10) -> list[str]:
    ids: list[str] = []
    for i in range(count):
        code, out, err, _ = await _bd_async(
            ["create", f"Issue {i}", "-l", "role:dev", "--type", "task", "--json"],
            workspace,
            password,
        )
        assert code == 0, f"bd create failed: {err}"
        data = json.loads(out)
        ids.append(data["id"])
    return ids


async def _get_issue(workspace: Path, password: str, issue_id: str) -> dict:
    code, out, err, _ = await _bd_async(["show", issue_id, "--json"], workspace, password)
    assert code == 0, f"bd show failed: {err}"
    data = json.loads(out)
    return data[0] if isinstance(data, list) else data


async def _list_comments(workspace: Path, password: str, issue_id: str) -> list[dict]:
    code, out, err, _ = await _bd_async(["comments", issue_id, "--json"], workspace, password)
    assert code == 0, f"bd comments failed: {err}"
    data = json.loads(out)
    return data if isinstance(data, list) else data.get("comments", [])


async def test_concurrent_claims_and_comments(
    beads_workspace: Path, dolt_server: tuple[str, int, str]
) -> None:
    _, _, password = dolt_server
    workspace = beads_workspace

    for round_num in range(5):
        issue_ids = await _create_issues(workspace, password)
        assert len(issue_ids) == 10

        claim_results = await asyncio.gather(
            *[
                _bd_async(
                    [
                        "ready",
                        "--claim",
                        "--unassigned",
                        "-l",
                        "role:dev",
                        "--actor",
                        f"dev-{i}",
                        "--json",
                    ],
                    workspace,
                    password,
                )
                for i in range(10)
            ]
        )

        durations = [d for *_, d in claim_results]
        for code, _, err, _ in claim_results:
            assert code == 0, f"bd ready --claim failed: {err}"

        claimed_ids: list[str] = []
        for _, out, _, _ in claim_results:
            data = json.loads(out)
            if isinstance(data, list):
                claimed_ids.extend(item["id"] for item in data)
            elif isinstance(data, dict):
                claimed_ids.append(data["id"])

        assert len(claimed_ids) == 10, (
            f"Round {round_num}: expected 10 claims, got {len(claimed_ids)}"
        )
        assert len(set(claimed_ids)) == 10, f"Round {round_num}: duplicate claims: {claimed_ids}"

        for issue_id in issue_ids:
            issue = await _get_issue(workspace, password, issue_id)
            assignees = issue.get("assignee") or issue.get("assignees") or []
            if isinstance(assignees, str):
                assignees = [assignees]
            assert len(assignees) <= 1, f"Issue {issue_id} has multiple assignees: {assignees}"

        comment_results = await asyncio.gather(
            *[
                _bd_async(
                    ["comment", issue_ids[0], f"Comment {i} from dev-{i}"],
                    workspace,
                    password,
                )
                for i in range(10)
            ]
        )

        for code, _, err, _ in comment_results:
            assert code == 0, f"bd comment failed: {err}"

        comments = await _list_comments(workspace, password, issue_ids[0])
        assert len(comments) >= 10, (
            f"Round {round_num}: expected >=10 comments, got {len(comments)}"
        )

        slowest = max(durations)
        log.info("concurrency_round_complete", round=round_num, slowest_s=round(slowest, 2))
