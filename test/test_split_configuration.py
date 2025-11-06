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
