import io
import json
from pathlib import Path

import pytest
from asf_sandbox_runtime import __main__ as entry
from asf_sandbox_runtime.tools import perform
from asf_sandbox_runtime.tools.list_files import list_files
from asf_sandbox_runtime.tools.read_file import read_file
from asf_sandbox_runtime.tools.run_command import run_command, truncate
from asf_sandbox_runtime.tools.write_file import write_file
from asf_sandbox_runtime.workspace import ActionError
from asf_tool_registry import (
    ListFilesRequest,
    ReadFileRequest,
    RunCommandRequest,
    RunCommandResult,
    ToolRequest,
    WriteFileRequest,
)


def run(root: Path, command: str, **fields: object) -> RunCommandResult:
    return run_command(root, RunCommandRequest.model_validate({"command": command, **fields}))


def test_run_returns_exit_code_and_output(tmp_path: Path) -> None:
    result = run(tmp_path, "echo out; echo err >&2; exit 3")
    assert result.model_dump(exclude={"duration_seconds"}) == {
        "exit_code": 3,
        "timed_out": False,
        "stdout": "out\n",
        "stderr": "err\n",
        "truncated": False,
    }


def test_run_uses_cwd_inside_workspace(tmp_path: Path) -> None:
    (tmp_path / "sub").mkdir()
    assert run(tmp_path, "pwd", cwd="sub").stdout.strip() == str((tmp_path / "sub").resolve())


def test_run_timeout_kills_the_whole_process_group(tmp_path: Path) -> None:
    # The background sleep would keep the pipes open if only bash were killed.
    result = run(tmp_path, "sleep 30 & sleep 30", timeout_seconds=0.5)
    assert result.timed_out
    assert result.exit_code < 0
    assert result.duration_seconds < 10


def test_run_truncates_long_output(tmp_path: Path) -> None:
    result = run(tmp_path, "head -c 5000 /dev/zero | tr '\\0' a", max_output_bytes=100)
    assert result.truncated
    assert "[4900 bytes truncated]" in result.stdout


def test_truncate_keeps_head_and_tail() -> None:
    assert truncate(b"abcdefghij", 4) == ("ab\n... [6 bytes truncated] ...\nij", True)
    assert truncate(b"abc", 4) == ("abc", False)


def test_write_then_read_and_list(tmp_path: Path) -> None:
    written = write_file(tmp_path, WriteFileRequest(path="src/app.py", content="print('hi')\n"))
    assert written.model_dump() == {"path": "src/app.py", "bytes_written": 12}

    read = read_file(tmp_path, ReadFileRequest(path="src/app.py"))
    assert read.model_dump() == {
        "path": "src/app.py",
        "content": "print('hi')\n",
        "truncated": False,
    }

    (tmp_path / ".git").mkdir()
    listing = list_files(tmp_path, ListFilesRequest(recursive=True))
    assert listing.model_dump() == {
        "entries": [
            {"path": "src", "is_dir": True, "size": 0},
            {"path": "src/app.py", "is_dir": False, "size": 12},
        ],
        "truncated": False,
    }


def test_read_truncates_and_list_caps_entries(tmp_path: Path) -> None:
    for name in "abc":
        (tmp_path / name).write_text("0123456789")
    assert read_file(tmp_path, ReadFileRequest(path="a", max_bytes=4)).model_dump() == {
        "path": "a",
        "content": "0123",
        "truncated": True,
    }
    listing = list_files(tmp_path, ListFilesRequest(max_entries=2))
    assert [e.path for e in listing.entries] == ["a", "b"]
    assert listing.truncated


@pytest.mark.parametrize(
    ("action", "code"),
    [
        (ReadFileRequest(path="../secret"), "outside_workspace"),
        (ReadFileRequest(path="/etc/passwd"), "outside_workspace"),
        (ReadFileRequest(path="link/passwd"), "outside_workspace"),
        (WriteFileRequest(path="../x", content=""), "outside_workspace"),
        (RunCommandRequest(command="ls", cwd=".."), "outside_workspace"),
        (ReadFileRequest(path="missing.py"), "not_found"),
        (ReadFileRequest(path="folder"), "not_a_file"),
        (WriteFileRequest(path="folder", content=""), "not_a_file"),
        (ListFilesRequest(path="file.txt"), "not_a_directory"),
        (RunCommandRequest(command="ls", cwd="file.txt"), "not_a_directory"),
    ],
)
def test_actions_reject_bad_paths(tmp_path: Path, action: ToolRequest, code: str) -> None:
    (tmp_path / "folder").mkdir()
    (tmp_path / "file.txt").write_text("x")
    (tmp_path / "link").symlink_to("/etc")
    with pytest.raises(ActionError) as exc:
        perform(tmp_path, action)
    assert exc.value.code == code


def test_entry_point_round_trip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ASF_WORKSPACE", str(tmp_path))
    monkeypatch.setattr("sys.stdin", io.StringIO('{"op": "run", "command": "echo hi"}'))
    out = io.StringIO()
    monkeypatch.setattr("sys.stdout", out)
    entry.main()
    assert json.loads(out.getvalue())["result"]["stdout"] == "hi\n"


@pytest.mark.parametrize(
    ("raw", "code"),
    [
        ('{"op": "delete_everything"}', "invalid_request"),
        ("not json", "invalid_request"),
        ('{"op": "read", "path": "../x"}', "outside_workspace"),
    ],
)
def test_entry_point_reports_errors(tmp_path: Path, raw: str, code: str) -> None:
    response = entry.handle(raw, tmp_path)
    assert response.result is None
    assert response.error is not None and response.error.code == code
