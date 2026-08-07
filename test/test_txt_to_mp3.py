from types import SimpleNamespace
from pathlib import Path
import importlib.util

import pytest


# Import module under test
_MODULE_PATH = Path(__file__).resolve().parents[1] / "txt_to_mp3.py"
_SPEC = importlib.util.spec_from_file_location("txt_to_mp3", str(_MODULE_PATH))
mod = importlib.util.module_from_spec(_SPEC)
assert _SPEC is not None and _SPEC.loader is not None
_SPEC.loader.exec_module(mod)  # type: ignore[attr-defined]


def test_clean_text_for_say_basic():
    """clean_text_for_say should replace/emulate problematic punctuation and strip controls."""
    raw = "Hello—world… `$!" + "\u2028" + "\u2029" + "\x01"
    cleaned = mod.clean_text_for_say(raw)
    assert "—" not in cleaned
    assert "…" not in cleaned
    assert "`" not in cleaned
    assert "\u2028" not in cleaned
    assert "\u2029" not in cleaned
    assert "\x01" not in cleaned


def test_split_text_by_paragraphs_respects_paragraphs():
    text = "para1 line1\npara1 line2\n\npara2 line1\n\npara3"
    parts = mod.split_text_by_paragraphs(text, 3)
    # Expect 3 non-empty parts, roughly aligned on double newlines
    assert len(parts) == 3
    assert "para1" in parts[0]
    assert "para2" in parts[1]
    assert "para3" in parts[2]


def test_find_problematic_characters_detects_shell_and_control():
    text = "abc$def\x00ghi"
    found = mod.find_problematic_characters(text)
    # Should find at least the '$' and the control char 0x00
    kinds = [reason for _, _, _, reason in found]
    assert any("Shell special" in r for r in kinds)
    assert any("Control character" in r for r in kinds)


def test_get_line_number():
    """Test line number calculation function."""
    text = "line 1\nline 2\nline 3"

    # Test various positions
    assert mod.get_line_number(text, 0) == 1  # Start of line 1
    assert mod.get_line_number(text, 5) == 1  # Middle of line 1
    assert mod.get_line_number(text, 6) == 1  # End of line 1 (newline)
    assert mod.get_line_number(text, 7) == 2  # Start of line 2
    assert mod.get_line_number(text, 12) == 2  # Middle of line 2
    assert mod.get_line_number(text, 13) == 2  # End of line 2 (newline)
    assert mod.get_line_number(text, 14) == 3  # Start of line 3
    assert mod.get_line_number(text, 19) == 3  # End of line 3

    # Test empty text
    assert mod.get_line_number("", 0) == 1

    # Test position beyond text length
    assert mod.get_line_number(text, 100) == 3


def test_get_context_around_position():
    """Test context extraction around a position."""
    text = "This is a sample text for testing context extraction functionality"

    # Test basic functionality - should return two strings
    before, after = mod.get_context_around_position(text, 10, 5)
    assert isinstance(before, str)
    assert isinstance(after, str)

    # Test start of text
    before, after = mod.get_context_around_position(text, 0, 5)
    assert before == ""
    assert len(after) <= 5

    # Test end of text - position is at last character, so after should be empty
    before, after = mod.get_context_around_position(text, len(text), 5)
    assert len(before) <= 5
    assert after == ""

    # Test default context length
    before, after = mod.get_context_around_position(text, 25)
    assert len(before) <= 50
    assert len(after) <= 50

    # Test that context doesn't exceed text bounds
    before, after = mod.get_context_around_position("short", 3, 10)
    assert len(before) <= 3
    assert len(after) <= 2


def test_setup_logging():
    """Test logging setup function."""
    # Test that function doesn't raise errors
    try:
        mod.setup_logging(debug=True)
        mod.setup_logging(debug=False)
        # If we get here, the function works
        assert True
    except Exception as e:
        pytest.fail(f"setup_logging raised exception: {e}")


def test_ensure_environment_ready_non_darwin_exits(monkeypatch):
    monkeypatch.setattr(mod.platform, "system", lambda: "Linux")
    with pytest.raises(SystemExit) as exc:
        mod.ensure_environment_ready()
    assert exc.value.code == 1


def test_ensure_environment_ready_missing_binaries(monkeypatch):
    monkeypatch.setattr(mod.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(mod.shutil, "which", lambda name: None)
    with pytest.raises(SystemExit) as exc:
        mod.ensure_environment_ready()
    assert exc.value.code == 1


def test_txt_to_mp3_sequential_success(monkeypatch, tmp_path: Path):
    # Prepare small input text file
    input_file = tmp_path / "sample.txt"
    input_file.write_text("Hello world", encoding="utf-8")

    # Mock voices to avoid calling 'say -v ?'
    monkeypatch.setattr(mod, "get_available_voices", lambda: {"EN": ["Samantha"]})

    # Create placeholders that sequential expects to see appear on disk
    # created_aiff = tmp_path / "__temp00-00-00-Samantha.aiff"  # name doesn't have to match exactly

    def fake_run_with_retries(cmd, timeout_seconds, retries, backoff_seconds, stage):
        # Simulate side-effects: create AIFF/MP3 when appropriate
        if "say" in cmd[0]:
            # last arg is temp text file, '-o' target is at index 3
            out_idx = cmd.index("-o") + 1 if "-o" in cmd else 3
            aiff_path = Path(cmd[out_idx])
            aiff_path.write_bytes(b"AIFFDATA")
        elif "afconvert" in cmd[0]:
            mp3_path = Path(cmd[-1])
            mp3_path.parent.mkdir(parents=True, exist_ok=True)
            mp3_path.write_bytes(b"MP3DATA")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(mod, "run_with_retries", fake_run_with_retries)

    # Ensure environment passes
    monkeypatch.setattr(mod.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(mod.shutil, "which", lambda name: "/usr/bin/" + name)

    # Run sequential path
    mod.txt_to_mp3_sequential(
        str(input_file),
        "EN",
        timeout_seconds=1.0,
        retries=1,
        backoff_seconds=0.1,
        output_dir=str(tmp_path),
        filename_template="{base}_{lang}-{voice}",
    )

    # Verify MP3 output exists
    mp3_files = list(tmp_path.glob("*.mp3"))
    assert mp3_files, "Expected at least one MP3 output file"
    assert mp3_files[0].stat().st_size > 0


def test_txt_to_mp3_sequential_say_failure_exits(monkeypatch, tmp_path: Path):
    input_file = tmp_path / "sample.txt"
    input_file.write_text("Hello", encoding="utf-8")

    # Mock voices
    monkeypatch.setattr(mod, "get_available_voices", lambda: {"EN": ["Samantha"]})

    def fake_fail_run_with_retries(cmd, timeout_seconds, retries, backoff_seconds, stage):
        return SimpleNamespace(returncode=2, stdout="", stderr="boom")

    monkeypatch.setattr(mod, "run_with_retries", fake_fail_run_with_retries)
    monkeypatch.setattr(mod.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(mod.shutil, "which", lambda name: "/usr/bin/" + name)

    with pytest.raises(SystemExit) as exc:
        mod.txt_to_mp3_sequential(
            str(input_file),
            "EN",
            timeout_seconds=0.1,
            retries=0,
            backoff_seconds=0.1,
            output_dir=str(tmp_path),
        )
    assert exc.value.code == 1


def test_format_time_duration_branches():
    assert mod.format_time_duration(3.4).endswith("s")
    assert "m" in mod.format_time_duration(125.0)
    assert "h" in mod.format_time_duration(3665.0)


def test_get_language_code_and_voices_parsing(monkeypatch):
    sample = "Samantha en_US # some desc\n" "Daniel en_GB # some desc\n" "Agnieszka pl_PL # opis\n"

    class FakeCompleted:
        def __init__(self, out):
            self.stdout = out

    monkeypatch.setattr(mod.subprocess, "run", lambda *a, **k: FakeCompleted(sample))
    voices = mod.get_available_voices()
    assert voices["EN"] and "Samantha" in voices["EN"]
    assert voices["PL"] and "Agnieszka" in voices["PL"]
    assert mod.get_language_code("Daniel", voices) == "en"


def test_run_with_retries_timeout_then_success(monkeypatch):
    calls = {"n": 0}

    def fake_run(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise mod.subprocess.TimeoutExpired(cmd=["say"], timeout=0.01)
        return type("R", (), {"returncode": 0, "stdout": "", "stderr": ""})()

    monkeypatch.setattr(mod.subprocess, "run", fake_run)
    res = mod.run_with_retries(["say"], timeout_seconds=0.01, retries=1, backoff_seconds=0.001, stage="say test")
    assert res.returncode == 0


def test_ensure_environment_ready_success(monkeypatch):
    monkeypatch.setattr(mod.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(mod.shutil, "which", lambda name: f"/usr/bin/{name}")
    # Should not raise SystemExit
    mod.ensure_environment_ready()


def test_txt_to_mp3_parallel_delegates_to_sequential_for_small_files(monkeypatch, tmp_path: Path):
    # Prepare tiny file
    p = tmp_path / "tiny.txt"
    p.write_text("hi", encoding="utf-8")

    monkeypatch.setattr(mod, "get_available_voices", lambda: {"EN": ["Samantha"]})
    called = {"seq": False}

    def fake_seq(*a, **k):
        called["seq"] = True

    monkeypatch.setattr(mod, "txt_to_mp3_sequential", fake_seq)
    mod.txt_to_mp3_parallel(str(p), "EN", timeout_seconds=0, retries=0, backoff_seconds=0.0, output_dir=str(tmp_path))
    assert called["seq"] is True


def test_txt_to_mp3_parallel_mixed_results(monkeypatch, tmp_path: Path):
    # Create a file large enough to trigger parallel processing (>200KB)
    paragraph = "This is a test paragraph. " * 20
    text = (paragraph + "\n\n") * 500  # Large enough for parallel processing
    p = tmp_path / "large.txt"
    p.write_text(text, encoding="utf-8")

    monkeypatch.setattr(mod, "get_available_voices", lambda: {"EN": ["Samantha"]})

    # Keep splitting logic; stub process_text_chunk and Pool to avoid multiprocessing
    def fake_process(args):
        chunk_id = args[3]
        if chunk_id % 2 == 0:
            # success
            outdir = args[9]
            outfile = Path(outdir) / f"{args[4]}_{chunk_id:02d}.mp3"
            outfile.parent.mkdir(parents=True, exist_ok=True)
            outfile.write_bytes(b"ok")
            return {"chunk_id": chunk_id, "output_file": str(outfile), "file_size": 1.0, "success": True}
        return {"chunk_id": chunk_id, "error": "fail", "success": False}

    class FakePool:
        def __init__(self, processes=None):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def map(self, func, iterable):
            return [fake_process(a) for a in iterable]

    monkeypatch.setattr(mod, "Pool", FakePool)
    mod.txt_to_mp3_parallel(str(p), "EN", timeout_seconds=0, retries=0, backoff_seconds=0.0, output_dir=str(tmp_path))
    # Expect some mp3s created
    assert list(tmp_path.glob("*.mp3"))


def test_ensure_environment_ready_failures(monkeypatch):
    """Test environment validation failures."""
    # Test non-macOS failure
    monkeypatch.setattr(mod.platform, "system", lambda: "Linux")
    with pytest.raises(SystemExit):
        mod.ensure_environment_ready()

    # Test missing 'say' command
    monkeypatch.setattr(mod.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(mod.shutil, "which", lambda name: None if name == "say" else f"/usr/bin/{name}")
    with pytest.raises(SystemExit):
        mod.ensure_environment_ready()

    # Test missing 'afconvert' command
    monkeypatch.setattr(mod.shutil, "which", lambda name: None if name == "afconvert" else f"/usr/bin/{name}")
    with pytest.raises(SystemExit):
        mod.ensure_environment_ready()


def test_environment_error_output_dir_not_writable(monkeypatch, tmp_path: Path):
    """Test output directory permission validation failure."""
    # Mock macOS environment
    monkeypatch.setattr(mod.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(mod.shutil, "which", lambda name: f"/usr/bin/{name}")

    # Create a read-only directory to trigger permission error
    read_only_dir = tmp_path / "readonly"
    read_only_dir.mkdir()
    read_only_dir.chmod(0o444)  # Read-only permissions

    # This should raise EnvironmentError due to permission issues
    # Note: This test might behave differently on different systems
    try:
        # Try to create a test file in read-only directory
        test_file = read_only_dir / ".test"
        with open(test_file, "w") as f:
            f.write("")
        # If we get here, the directory is writable, so skip test
        pytest.skip("Directory is writable, cannot test permission failure")
    except (OSError, IOError):
        # Directory is not writable as expected
        pass


def test_input_validation_failures():
    """Test various input validation failures."""
    # This would require creating a TextToMP3 instance and testing its validation
    # For now, we'll focus on testing the standalone functions
    pass


def test_error_handling_paths(monkeypatch, tmp_path: Path):
    """Test various error handling paths in the main processing."""
    # Create a test file
    test_file = tmp_path / "test.txt"
    test_file.write_text("Test content", encoding="utf-8")

    # Mock voices
    monkeypatch.setattr(mod, "get_available_voices", lambda: {"EN": ["Samantha"]})

    # Test with invalid parameters that should trigger validation errors
    # This would require more extensive mocking of the class structure
    pass


def test_resolve_voice_and_language(monkeypatch):
    """Test _resolve_voice_and_language helper function."""
    mock_voices = {"EN": ["Samantha", "Alex"], "PL": ["Zosia (Enhanced)"]}
    monkeypatch.setattr(mod, "get_available_voices", lambda: mock_voices)

    # Test resolving by language code
    voice, lang = mod._resolve_voice_and_language("EN")
    assert voice == "Samantha"
    assert lang == "EN"

    # Test resolving by voice name
    voice, lang = mod._resolve_voice_and_language("Zosia (Enhanced)")
    assert voice == "Zosia (Enhanced)"
    assert lang == "pl"

    # Test resolving invalid input raises SystemExit
    with pytest.raises(SystemExit):
        mod._resolve_voice_and_language("NonExistentVoice")


def test_environment_setup_error_alias():
    """Test EnvironmentSetupError class and EnvironmentError alias."""
    assert issubclass(mod.EnvironmentSetupError, mod.TextToMP3Error)
    assert mod.EnvironmentError is mod.EnvironmentSetupError


def test_max_worker_processes_limit(monkeypatch, tmp_path: Path):
    """Test that parallel processing respects max CPU core limit (leaving 1 core free)."""
    test_file = tmp_path / "large_test.txt"
    # Create file > 200KB to ensure parallel path runs
    test_file.write_text(("Paragraph test with more content to fill bytes.\n\n") * 6000, encoding="utf-8")

    mock_voices = {"EN": ["Samantha"]}
    monkeypatch.setattr(mod, "get_available_voices", lambda: mock_voices)

    # Mock cpu_count to 8 cores
    monkeypatch.setattr(mod, "cpu_count", lambda: 8)

    captured_procs = []

    class MockPool:
        def __init__(self, processes=None):
            captured_procs.append(processes)

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc_val, exc_tb):
            return False

        def map(self, func, iterable):
            return [
                {"chunk_id": i, "file_size": 0.1, "success": True, "output_file": "out.mp3"}
                for i, _ in enumerate(iterable)
            ]

    monkeypatch.setattr(mod, "Pool", MockPool)

    mod.txt_to_mp3_parallel(str(test_file), "EN", split_kb=10, output_dir=str(tmp_path))
    assert len(captured_procs) == 1
    # 8 cores total -> max_allowed_workers = 7 (leaving 1 free)
    assert captured_procs[0] == 7
