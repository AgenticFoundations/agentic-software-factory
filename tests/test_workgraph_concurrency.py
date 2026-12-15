import asyncio
import json
import subprocess
from pathlib import Path

from conftest import BD_BIN, bd_env

BD_TIMEOUT_SECONDS = 30


async def _bd_async(args: list[str], cwd: Path, password: str) -> tuple[int, str, str]:
    proc = await asyncio.create_subprocess_exec(
        BD_BIN,
        *args,
        cwd=str(cwd),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env=bd_env(password),
    )
    try:
        stdout, stderr = await asyncio.wait_for(proc.communicate(), BD_TIMEOUT_SECONDS)
    except TimeoutError:
        proc.kill()
        raise
    return proc.returncode or 0, stdout.decode(), stderr.decode()


def _bd(args: list[str], cwd: Path, password: str) -> tuple[int, str, str]:
    result = subprocess.run(
        [BD_BIN, *args],
        cwd=str(cwd),
        capture_output=True,
        timeout=BD_TIMEOUT_SECONDS,
        env=bd_env(password),
    )
    return result.returncode, result.stdout.decode(), result.stderr.decode()


def _bd_create_issues(workspace: Path, password: str) -> list[str]:
    ids: list[str] = []
    for i in range(10):
        code, out, err = _bd(
            ["create", f"Issue {i}", "-l", "role:dev", "--type", "task", "--json"],
            workspace,
            password,
        )
        assert code == 0, f"bd create failed: {err}"
        ids.append(json.loads(out)["id"])
    return ids


def _bd_show(workspace: Path, password: str, issue_id: str) -> dict:
    code, out, err = _bd(["show", issue_id, "--json"], workspace, password)
    assert code == 0, f"bd show failed: {err}"
    data = json.loads(out)
    assert isinstance(data, list), "bd show --json answers a list of issues"
    assert len(data) == 1
    return data[0]


def _bd_comments(workspace: Path, password: str, issue_id: str) -> list[dict]:
    code, out, err = _bd(["comments", issue_id, "--json"], workspace, password)
    assert code == 0, f"bd comments failed: {err}"
    data = json.loads(out)
    assert isinstance(data, list), "bd comments --json answers a list of comments"
    return data


async def _claim_round(workspace: Path, password: str) -> list[tuple[int, str, str]]:
    return await asyncio.gather(
        *(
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
        )
    )


async def _comment_round(workspace: Path, password: str, issue_id: str) -> list[str]:
    comments = [f"Comment {i} from dev-{i}" for i in range(10)]
    results = await asyncio.gather(
        *(_bd_async(["comment", issue_id, text], workspace, password) for text in comments)
    )
    for code, _, err in results:
        assert code == 0, f"bd comment failed: {err}"
    return comments


def test_concurrent_claims_and_comments(
    beads_workspace: Path, dolt_server: tuple[str, int, str]
) -> None:
    _, _, password = dolt_server
    workspace = beads_workspace

    for round_num in range(5):
        issue_ids = _bd_create_issues(workspace, password)

        results = asyncio.run(_claim_round(workspace, password))

        claim_by_actor: dict[str, list[dict]] = {}
        for i, (code, out, err) in enumerate(results):
            assert code == 0, f"bd ready --claim failed: {err}"
            data = json.loads(out)
            assert isinstance(data, list), "bd ready --claim --json answers a list of issues"
            claim_by_actor[f"dev-{i}"] = data
        claimed_ids = {issue["id"] for issues in claim_by_actor.values() for issue in issues}
        assert claimed_ids == set(issue_ids), (
            f"Round {round_num}: claims covered {claimed_ids}, expected {set(issue_ids)}"
        )

        for actor, issues in claim_by_actor.items():
            for issue in issues:
                stored = _bd_show(workspace, password, issue["id"])
                assert stored["assignee"] == actor, (
                    f"Issue {issue['id']} is assigned to {stored['assignee']}, not {actor}"
                )
                assert stored["status"] == "in_progress", (
                    f"Issue {issue['id']} has status {stored['status']}, not in_progress"
                )

        comments_sent = asyncio.run(_comment_round(workspace, password, issue_ids[0]))

        stored_comments = _bd_comments(workspace, password, issue_ids[0])
        assert len(stored_comments) == 10, (
            f"Round {round_num}: expected 10 comments, got {len(stored_comments)}"
        )
        texts = {comment["text"] for comment in stored_comments}
        assert texts == set(comments_sent), f"Round {round_num}: comment texts differ: {texts}"
