import os
import stat
import subprocess
import sys
from pathlib import Path
import pytest


def _make_executable(path: Path) -> None:
    mode = path.stat().st_mode
    path.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


@pytest.mark.parametrize("test_file", ["TeXTforTest_012KB.txt", "TeXTforTest_299KB.txt"])
def test_general_process_creates_mp3(tmp_path: Path, test_file: str):
    """End-to-end run: invoke txt_to_mp3.py on the provided test files.

    This test creates fake `say` and `afconvert` executables in a temporary
    bin directory and prepends it to PATH so the script will execute them
    instead of the system binaries. It removes older MP3 files from
    `test/tmp-mp3/` before running and asserts that at least one MP3 is
    created and non-empty.

    Args:
        tmp_path: Pytest fixture providing temporary directory
        test_file: Name of the test file to process
    """

    repo = Path(__file__).resolve().parents[1]
    input_file = repo / "test" / test_file
    assert input_file.exists(), f"Test input file not found: {input_file}"

    out_dir = repo / "test" / "tmp-mp3"
    # Clean previous outputs
    if out_dir.exists():
        for p in out_dir.glob("*.mp3"):
            try:
                p.unlink()
            except OSError:
                pass
    else:
        out_dir.mkdir(parents=True)

    # Create fake bin directory with small shell wrappers for `say` and `afconvert`.
    bin_dir = tmp_path / "fake_bin"
    bin_dir.mkdir()

    say_script = bin_dir / "say"
    say_script.write_text(
        """#!/bin/sh
if [ "$1" = "-v" ] && [ "$2" = "?" ]; then
  printf 'Zosia (Enhanced) pl_PL # Polish enhanced voice\nSamantha en_US # US English\n'
  exit 0
fi
out=""
prev=""
for arg in "$@"; do
  if [ "$prev" = "-o" ]; then
    out="$arg"
    break
  fi
  case "$arg" in
    *.aiff|*.aif)
      out="$arg";
      break
      ;;
  esac
  prev="$arg"
done
if [ -n "$out" ]; then
  mkdir -p "$(dirname "$out")"
  printf 'AIFFDATA' > "$out"
fi
exit 0
"""
    )
    _make_executable(say_script)

    af_script = bin_dir / "afconvert"
    af_script.write_text(
        """#!/bin/sh
# last argument is the output file
while [ $# -gt 1 ]; do
    if [ "$1" = "-d" ]; then
        codec="$2"
        shift 2
    elif [ "$1" = "-f" ]; then
        format="$2"
        shift 2
    else
        shift
    fi
done
out="$1"
if [ -n "$out" ]; then
    mkdir -p "$(dirname "$out")"
    printf 'MP3DATA' > "$out"
fi
exit 0
"""
    )
    _make_executable(af_script)

    env = os.environ.copy()
    env["PATH"] = str(bin_dir) + os.pathsep + env.get("PATH", "")

    # Run the script using the same Python interpreter
    cmd = [
        sys.executable,
        str(repo / "txt_to_mp3.py"),
        str(input_file),
        "Zosia (Enhanced)",
        "--output-dir",
        str(out_dir),
    ]

    proc = subprocess.run(
        cmd, cwd=str(repo), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=120
    )
    print(proc.stdout)

    # Verify MP3 outputs
    mp3_files = list(out_dir.glob("*.mp3"))
    assert mp3_files, f"No MP3 files created in {out_dir}"
    for f in mp3_files:
        assert f.stat().st_size > 0, f"Empty mp3 file created: {f}"
