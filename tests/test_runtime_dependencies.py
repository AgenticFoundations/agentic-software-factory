import re
import subprocess

from conftest import BD_BIN


def test_bd_is_installed() -> None:
    result = subprocess.run([BD_BIN, "version"], capture_output=True, timeout=60)
    assert result.returncode == 0
    # Developers install with brew, which takes the latest; the exact pin is enforced
    # in CI and the image.
    version = re.search(r"bd version (\d+\.\d+\.\d+)", result.stdout.decode())
    assert version is not None, result.stdout.decode() + result.stderr.decode()
    major, minor = (int(part) for part in version.group(1).split(".")[:2])
    assert (major, minor) >= (1, 4)
