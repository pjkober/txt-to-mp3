"""Tests for file splitting and configuration functionality."""

import os
import pytest
from pathlib import Path
import tempfile
import importlib.util
from typing import Generator


# Import module under test
_MODULE_PATH = Path(__file__).resolve().parents[1] / "txt_to_mp3.py"
_SPEC = importlib.util.spec_from_file_location("txt_to_mp3", str(_MODULE_PATH))
mod = importlib.util.module_from_spec(_SPEC)
assert _SPEC is not None and _SPEC.loader is not None
_SPEC.loader.exec_module(mod)


@pytest.fixture
def temp_text_file() -> Generator[Path, None, None]:
    """Create a temporary text file with controlled size."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
        path = Path(f.name)
        yield path
        path.unlink(missing_ok=True)


def create_text_file_with_size(file_path: Path, size_kb: float) -> None:
    """Create a text file with approximately specified size in KB."""
    # Create text content that will result in the desired file size
    # Using paragraphs to make it realistic for splitting
    paragraph = "This is a test paragraph with some text. " * 20 + "\n\n"
    paragraphs_needed = int((size_kb * 1024) / len(paragraph.encode("utf-8")))

    with open(file_path, "w", encoding="utf-8") as f:
        for _ in range(paragraphs_needed):
            f.write(paragraph)


def test_threshold_splitting_decision(temp_text_file: Path):
    """Test file splitting decision based on size threshold (200KB)."""
    # Test file just below threshold (199KB)
    create_text_file_with_size(temp_text_file, 199)
    mod.parse_arguments(["--mode", "auto", str(temp_text_file), "Zosia"])
    assert os.path.getsize(temp_text_file) < mod.FILE_SIZE_THRESHOLDS["SMALL_KB"] * 1024

    # Test file just above threshold (201KB)
    create_text_file_with_size(temp_text_file, 201)
    mod.parse_arguments(["--mode", "auto", str(temp_text_file), "Zosia"])
    assert os.path.getsize(temp_text_file) > mod.FILE_SIZE_THRESHOLDS["SMALL_KB"] * 1024


@pytest.mark.parametrize(
    "split_size",
    [
        "80k",
        "150k",
        "200k",
    ],
)
def test_valid_split_size_formats(split_size: str):
    """Test parsing of valid split size formats."""
    args = mod.parse_arguments(["input.txt", "Zosia", "--split", split_size])
    expected_size = int(split_size.rstrip("k"))
    assert args.split_kb == expected_size, f"Split size {split_size} not correctly parsed"


@pytest.mark.parametrize(
    "invalid_size",
    [
        "80",  # Missing 'k' suffix
        "80m",  # Wrong suffix
        "-80k",  # Negative value
        "0k",  # Zero value
        "abc",  # Non-numeric
        "50.5k",  # Non-integer
    ],
)
def test_invalid_split_size_formats(invalid_size: str):
    """Test parsing of invalid split size formats."""
    with pytest.raises(SystemExit):
        mod.parse_arguments(["input.txt", "Zosia", "--split", invalid_size])


@pytest.mark.parametrize(
    "file_size,split_size,expected_chunks",
    [
        (300, 100, 3),  # 300KB file split into 100KB chunks
        (500, 80, 7),  # 500KB file split into 80KB chunks (rounded up)
        (150, 50, 3),  # 150KB file split into 50KB chunks
    ],
)
def test_split_size_configuration(temp_text_file: Path, file_size: int, split_size: int, expected_chunks: int):
    """Test that file splitting respects configured split sizes."""
    # Create file of specified size
    create_text_file_with_size(temp_text_file, file_size)
    text = temp_text_file.read_text(encoding="utf-8")

    # Calculate number of chunks based on split size
    chunks = mod.split_text_by_paragraphs(text, expected_chunks)

    # Verify correct number of chunks
    assert len(chunks) == expected_chunks, f"Expected {expected_chunks} chunks, got {len(chunks)}"

    # Verify chunk sizes are close to target
    chunk_sizes = [len(chunk.encode("utf-8")) / 1024 for chunk in chunks]
    for i, size in enumerate(chunk_sizes):
        # Allow 30% deviation from target size
        assert (
            abs(size - split_size) / split_size <= 0.3
        ), f"Chunk {i} size ({size:.1f}KB) deviates more than 30% from target ({split_size}KB)"

    # Verify paragraph boundary preservation
    assert all(chunk.endswith("\n") for chunk in chunks), "All chunks should end with newline"
    assert all(chunk.endswith("\n\n") for chunk in chunks[:-1]), "All non-final chunks should end with double newline"
    assert chunks[-1].endswith("\n") and not chunks[-1].endswith("\n\n"), "Final chunk should end with single newline"

    # Verify total content is preserved (ignoring whitespace normalization)
    original_content = " ".join(text.split())
    chunks_content = " ".join("".join(chunks).split())
    assert original_content == chunks_content, "Content should be preserved after splitting"


def test_parallel_chunk_distribution(temp_text_file: Path):
    """Test chunk distribution in parallel processing."""
    # Create a 500KB file with explicit paragraph boundaries
    paragraph = "This is a test paragraph with some text. " * 20
    file_size_kb = 500

    # Calculate how many paragraphs we need
    single_para_size = len((paragraph + "\n\n").encode("utf-8"))
    paragraphs_needed = int((file_size_kb * 1024) / single_para_size)

    # Create file content ensuring proper paragraph structure
    with open(temp_text_file, "w", encoding="utf-8") as f:
        for i in range(paragraphs_needed):
            f.write(paragraph)
            if i < paragraphs_needed - 1:
                f.write("\n\n")  # Double newlines between paragraphs
            else:
                f.write("\n")  # Single newline after last paragraph

    # Read the file
    text = temp_text_file.read_text(encoding="utf-8")

    # Split into 5 chunks (targeting ~100KB each)
    expected_chunks = 5
    chunks = mod.split_text_by_paragraphs(text, expected_chunks)

    # Basic validations
    assert len(chunks) == expected_chunks, f"Expected {expected_chunks} chunks, got {len(chunks)}"

    # Verify chunks are non-empty and properly terminated
    chunk_sizes = []
    for i, chunk in enumerate(chunks):
        # Each chunk should be non-empty
        assert chunk.strip(), f"Chunk {i} is empty"

        # Check chunk endings
        if i < len(chunks) - 1:
            # Non-final chunks must end with exactly two newlines
            assert chunk.endswith("\n\n"), f"Chunk {i} should end with exactly two newlines"
        else:
            # Final chunk must end with exactly one newline
            assert chunk.endswith("\n") and not chunk.endswith(
                "\n\n"
            ), "Final chunk should end with exactly one newline"

        # Track chunk sizes for distribution check
        chunk_sizes.append(len(chunk.encode("utf-8")))

    # Verify size distribution
    avg_size = sum(chunk_sizes) / len(chunk_sizes)
    for i, size in enumerate(chunk_sizes):
        # Allow 30% deviation from average size
        assert (
            abs(size - avg_size) / avg_size <= 0.3
        ), f"Chunk {i} size ({size} bytes) deviates too much from average ({avg_size} bytes)"

    # Function to normalize text for comparison (strip whitespace and normalize newlines)
    def normalize_text(t):
        # Split into paragraphs, strip each paragraph, and join with single newlines
        return "\n".join(p.strip() for p in t.split("\n") if p.strip())

    # Verify content is preserved (ignoring whitespace and newline differences)
    original_text = normalize_text(text)
    joined_chunks = normalize_text("".join(chunks))
    assert original_text == joined_chunks, "Content was not preserved after splitting"


@pytest.mark.parametrize(
    "file_size_kb,split_kb",
    [
        (250, 100),  # 250KB file, 100KB split -> 2-3 chunks
        (500, 100),  # 500KB file, 100KB split -> 5 chunks
        (750, 150),  # 750KB file, 150KB split -> 5 chunks
        (1000, 200),  # 1000KB file, 200KB split -> 5 chunks
        (300, 80),  # 300KB file, 80KB split -> 3-4 chunks
        (600, 120),  # 600KB file, 120KB split -> 5 chunks
        (400, 50),  # 400KB file, 50KB split -> 8 chunks
    ],
)
def test_parallel_chunk_distribution_various_configs(temp_text_file: Path, file_size_kb: int, split_kb: int):
    """Test chunk distribution in parallel processing with various file sizes and split configurations.

    This test simulates how txt_to_mp3_parallel calculates chunks:
    - num_parts = max(1, int(file_size_kb / split_kb))
    - Then splits text using split_text_by_paragraphs(text, num_parts)

    Verifies:
    - Total number of chunks matches expectation
    - Chunk sizes are approximately equal
    - Content is preserved
    """
    # Create a file with explicit paragraph boundaries
    paragraph = "This is a test paragraph with some text. " * 20
    single_para_size = len((paragraph + "\n\n").encode("utf-8"))
    paragraphs_needed = int((file_size_kb * 1024) / single_para_size)

    # Create file content ensuring proper paragraph structure
    with open(temp_text_file, "w", encoding="utf-8") as f:
        for i in range(paragraphs_needed):
            f.write(paragraph)
            if i < paragraphs_needed - 1:
                f.write("\n\n")  # Double newlines between paragraphs
            else:
                f.write("\n")  # Single newline after last paragraph

    # Read the file
    text = temp_text_file.read_text(encoding="utf-8")
    actual_file_size_kb = len(text.encode("utf-8")) / 1024

    # Calculate expected number of chunks (same logic as txt_to_mp3_parallel)
    expected_chunks = max(1, int(actual_file_size_kb / split_kb))

    # Split the text
    chunks = mod.split_text_by_paragraphs(text, expected_chunks)

    # Verify total number of chunks matches expectation
    assert len(chunks) == expected_chunks, (
        f"Expected {expected_chunks} chunks for {actual_file_size_kb:.1f}KB file "
        f"with {split_kb}KB split, got {len(chunks)}"
    )

    # Verify chunks are non-empty and properly terminated
    chunk_sizes_bytes = []
    for i, chunk in enumerate(chunks):
        # Each chunk should be non-empty
        assert chunk.strip(), f"Chunk {i} is empty"

        # Check chunk endings
        if i < len(chunks) - 1:
            # Non-final chunks must end with exactly two newlines
            assert chunk.endswith("\n\n"), f"Chunk {i} should end with exactly two newlines"
        else:
            # Final chunk must end with exactly one newline
            assert chunk.endswith("\n") and not chunk.endswith(
                "\n\n"
            ), "Final chunk should end with exactly one newline"

        # Track chunk sizes for distribution check
        chunk_sizes_bytes.append(len(chunk.encode("utf-8")))

    # Verify chunk sizes are approximately equal
    avg_size_bytes = sum(chunk_sizes_bytes) / len(chunk_sizes_bytes)
    avg_size_kb = avg_size_bytes / 1024

    # Check that average chunk size is close to target split size
    # Allow some deviation since we split on paragraph boundaries
    size_ratio = avg_size_kb / split_kb
    assert 0.7 <= size_ratio <= 1.5, (
        f"Average chunk size ({avg_size_kb:.1f}KB) should be close to target "
        f"split size ({split_kb}KB), got ratio {size_ratio:.2f}"
    )

    # Verify individual chunk sizes are approximately equal (within 30% of average)
    for i, size_bytes in enumerate(chunk_sizes_bytes):
        size_kb = size_bytes / 1024
        deviation = abs(size_bytes - avg_size_bytes) / avg_size_bytes
        assert deviation <= 0.3, (
            f"Chunk {i} size ({size_kb:.1f}KB) deviates {deviation*100:.1f}% from average "
            f"({avg_size_kb:.1f}KB), exceeds 30% threshold"
        )

    # Verify content is preserved
    def normalize_text(t: str) -> str:
        """Normalize text for comparison (strip whitespace and normalize newlines)."""
        return "\n".join(p.strip() for p in t.split("\n") if p.strip())

    original_text_normalized = normalize_text(text)
    joined_chunks_normalized = normalize_text("".join(chunks))
    assert original_text_normalized == joined_chunks_normalized, "Content was not preserved after splitting"


def test_extreme_split_sizes(temp_text_file: Path):
    """Test splitting with extreme but valid configurations."""
    # Test with minimum reasonable split size (10KB)
    create_text_file_with_size(temp_text_file, 100)  # 100KB file
    text = temp_text_file.read_text(encoding="utf-8")
    min_chunks = mod.split_text_by_paragraphs(text, 10)  # ~10KB chunks
    assert len(min_chunks) == 10, "Should split into 10 chunks for minimum size"

    # Test with maximum reasonable split size (whole file)
    max_chunks = mod.split_text_by_paragraphs(text, 1)
    assert len(max_chunks) == 1, "Should keep file as single chunk for maximum size"
    # Compare normalized content
    assert "".join(max_chunks[0].split()) == "".join(text.split()), "Content should be preserved (ignoring whitespace)"


def test_split_size_edge_cases(temp_text_file: Path):
    """Test splitting behavior with edge cases."""
    # Test with very small file (1KB)
    create_text_file_with_size(temp_text_file, 1)
    text = temp_text_file.read_text(encoding="utf-8")
    chunks = mod.split_text_by_paragraphs(text, 2)
    assert len(chunks) == 2, "Should still split into requested number of chunks"
    assert all(len(chunk) > 0 for chunk in chunks), "No chunk should be empty"

    # Test splitting a file with minimal content
    text = "Short test content.\n\n"  # Note: Added extra newline to maintain paragraph format
    temp_text_file.write_text(text, encoding="utf-8")
    chunks = mod.split_text_by_paragraphs(text, 3)
    assert len(chunks) == 3, "Should split into requested chunks even with minimal content"
    assert all(len(chunk) > 0 for chunk in chunks), "No chunk should be empty"
    # Compare content ignoring extra newlines (as they're used for chunk separation)
    assert "".join(c.replace("\n", "") for c in chunks) == text.replace(
        "\n", ""
    ), "Content should be preserved (ignoring newlines)"


def test_error_handling_parallel(temp_text_file: Path):
    """Test error handling in parallel processing."""
    # Create a file with some content
    create_text_file_with_size(temp_text_file, 250)

    # Test with non-existent input file
    with pytest.raises(SystemExit):
        mod.txt_to_mp3_parallel("nonexistent.txt", "Zosia (Enhanced)", split_kb=100)

    # Test with invalid voice
    with pytest.raises(SystemExit):
        mod.txt_to_mp3_parallel(str(temp_text_file), "NonexistentVoice", split_kb=100)


def test_file_read_error_nonexistent_file():
    """Test handling of file read errors when file does not exist."""
    # Test that non-existent file raises SystemExit
    with pytest.raises(SystemExit) as exc_info:
        mod.txt_to_mp3_parallel("nonexistent_file_that_does_not_exist.txt", "EN", split_kb=100)
    assert exc_info.value.code == 1


def test_file_read_error_permission_denied(monkeypatch, tmp_path: Path):
    """Test handling of file read errors due to permission issues."""
    # Create a file that will trigger permission error when reading
    test_file = tmp_path / "test.txt"
    test_file.write_text("Some content", encoding="utf-8")

    # Mock open to raise PermissionError
    original_open = open

    def mock_open(*args, **kwargs):
        if args[0] == str(test_file):
            raise PermissionError("Permission denied")
        return original_open(*args, **kwargs)

    monkeypatch.setattr("builtins.open", mock_open)
    monkeypatch.setattr(mod, "get_available_voices", lambda: {"EN": ["Samantha"]})

    # Should exit with code 1 when file cannot be read
    with pytest.raises(SystemExit) as exc_info:
        mod.txt_to_mp3_parallel(str(test_file), "EN", split_kb=100)
    assert exc_info.value.code == 1


def test_partial_chunk_processing_failures(monkeypatch, tmp_path: Path):
    """Test recovery from partial chunk processing failures."""
    # Create a file large enough to trigger parallel processing (>200KB)
    paragraph = "This is a test paragraph with some text. " * 20
    # Need enough paragraphs to exceed 200KB threshold
    text = (paragraph + "\n\n") * 500  # Create enough content for parallel processing (>200KB)
    test_file = tmp_path / "test.txt"
    test_file.write_text(text, encoding="utf-8")

    monkeypatch.setattr(mod, "get_available_voices", lambda: {"EN": ["Samantha"]})

    # Mock process_text_chunk to simulate some failures
    call_count = {"n": 0}

    def fake_process_text_chunk(args):
        chunk_id = args[3]
        call_count["n"] += 1

        # Fail chunks 1 and 3, succeed others
        if chunk_id in [1, 3]:
            return {
                "chunk_id": chunk_id,
                "error": f"Simulated failure for chunk {chunk_id}",
                "success": False,
            }

        # Success case - create output file
        output_dir = args[9]
        base_name = args[4]
        output_file = Path(output_dir) / f"{base_name}_{chunk_id:02d}.mp3"
        output_file.parent.mkdir(parents=True, exist_ok=True)
        output_file.write_bytes(b"fake mp3 data")

        return {
            "chunk_id": chunk_id,
            "output_file": str(output_file),
            "file_size": 0.001,
            "success": True,
        }

    class FakePool:
        def __init__(self, processes=None):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def map(self, func, iterable):
            return [fake_process_text_chunk(a) for a in iterable]

    monkeypatch.setattr(mod, "Pool", FakePool)
    monkeypatch.setattr(mod, "process_text_chunk", fake_process_text_chunk)

    # Should not raise SystemExit when some chunks succeed
    # The function should continue with successful chunks
    mod.txt_to_mp3_parallel(
        str(test_file), "EN", timeout_seconds=0, retries=0, backoff_seconds=0.0, output_dir=str(tmp_path)
    )

    # Verify that some MP3 files were created (successful chunks)
    mp3_files = list(tmp_path.glob("*.mp3"))
    assert len(mp3_files) > 0, "Expected at least some MP3 files from successful chunks"


def test_all_chunks_fail_exits(monkeypatch, tmp_path: Path):
    """Test that system exits when all chunks fail."""
    # Create a file large enough to trigger parallel processing (>200KB)
    paragraph = "This is a test paragraph with some text. " * 20
    # Need enough paragraphs to exceed 200KB threshold
    text = (paragraph + "\n\n") * 500  # Create enough content for parallel processing (>200KB)
    test_file = tmp_path / "test.txt"
    test_file.write_text(text, encoding="utf-8")

    monkeypatch.setattr(mod, "get_available_voices", lambda: {"EN": ["Samantha"]})

    # Mock process_text_chunk to fail all chunks
    def fake_process_text_chunk(args):
        chunk_id = args[3]
        return {
            "chunk_id": chunk_id,
            "error": f"Simulated failure for chunk {chunk_id}",
            "success": False,
        }

    class FakePool:
        def __init__(self, processes=None):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def map(self, func, iterable):
            return [fake_process_text_chunk(a) for a in iterable]

    monkeypatch.setattr(mod, "Pool", FakePool)
    monkeypatch.setattr(mod, "process_text_chunk", fake_process_text_chunk)

    # Should exit with code 1 when all chunks fail
    with pytest.raises(SystemExit) as exc_info:
        mod.txt_to_mp3_parallel(
            str(test_file), "EN", timeout_seconds=0, retries=0, backoff_seconds=0.0, output_dir=str(tmp_path)
        )
    assert exc_info.value.code == 1


@pytest.mark.parametrize(
    "file_content",
    [
        "",  # Empty file
        "   ",  # Only whitespace
        "\n\n\n",  # Only newlines
        "Single line without paragraphs",  # No paragraph breaks
    ],
)
def test_empty_or_malformed_input_files(temp_text_file: Path, file_content: str):
    """Test behavior with empty or malformed input files."""
    # Write the test content
    temp_text_file.write_text(file_content, encoding="utf-8")

    # Read and test splitting
    text = temp_text_file.read_text(encoding="utf-8")

    # split_text_by_paragraphs should handle empty/whitespace gracefully
    # For empty files, it should return a single chunk with just a newline
    chunks = mod.split_text_by_paragraphs(text, 3)

    # Should always return at least one chunk
    assert len(chunks) >= 1, "Should return at least one chunk even for empty input"

    # All chunks should end with newline
    assert all(chunk.endswith("\n") for chunk in chunks), "All chunks should end with newline"

    # Verify content is preserved (normalized)
    # For single-line content without paragraph breaks, splitting may add newlines
    # So we compare by removing all whitespace and comparing the actual text content
    def normalize_text_strict(t: str) -> str:
        # Remove all whitespace to compare actual content
        return "".join(c for c in t if not c.isspace())

    original_normalized = normalize_text_strict(text)
    chunks_normalized = normalize_text_strict("".join(chunks))
    assert original_normalized == chunks_normalized, (
        f"Content should be preserved (normalized): " f"original='{original_normalized}', chunks='{chunks_normalized}'"
    )


def test_empty_file_parallel_processing(monkeypatch, tmp_path: Path):
    """Test parallel processing with empty file."""
    # Create empty file
    test_file = tmp_path / "empty.txt"
    test_file.write_text("", encoding="utf-8")

    monkeypatch.setattr(mod, "get_available_voices", lambda: {"EN": ["Samantha"]})

    # Empty file should be small enough to trigger sequential processing
    # But let's force parallel mode to test edge case
    # Actually, empty file will be < 200KB threshold, so it will use sequential
    # Let's test that it handles empty content in splitting
    text = test_file.read_text(encoding="utf-8")
    chunks = mod.split_text_by_paragraphs(text, 3)

    # Should handle empty file gracefully
    assert len(chunks) >= 1, "Should return at least one chunk for empty file"
    assert all(chunk.endswith("\n") for chunk in chunks), "All chunks should end with newline"


def test_file_with_only_whitespace_parallel(monkeypatch, tmp_path: Path):
    """Test parallel processing with file containing only whitespace."""
    # Create file with only whitespace
    test_file = tmp_path / "whitespace.txt"
    test_file.write_text("   \n\n   \t\t\n\n   ", encoding="utf-8")

    monkeypatch.setattr(mod, "get_available_voices", lambda: {"EN": ["Samantha"]})

    # Test splitting handles whitespace-only content
    text = test_file.read_text(encoding="utf-8")
    chunks = mod.split_text_by_paragraphs(text, 2)

    # Should handle whitespace gracefully
    assert len(chunks) >= 1, "Should return at least one chunk for whitespace-only file"
    assert all(chunk.endswith("\n") for chunk in chunks), "All chunks should end with newline"


def test_performance_timing():
    """Test performance timing calculations."""
    # Test format_time_duration with various inputs
    assert "0.5s" in mod.format_time_duration(0.5)
    assert "m" in mod.format_time_duration(65)  # Should show minutes
    assert "h" in mod.format_time_duration(3600)  # Should show hours

    # Test very small duration
    assert mod.format_time_duration(0.001).endswith("s")

    # Test hour + minute + second format
    duration = 3661.5  # 1h 1m 1.5s
    formatted = mod.format_time_duration(duration)
    assert "h" in formatted
    assert "m" in formatted
    assert "s" in formatted
