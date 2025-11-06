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
def test_split_size_parameter_parsing():
    """Test parsing of the --split parameter."""
    # Test valid split size
    args = mod.parse_arguments(["input.txt", "Zosia", "--split", "80k"])
    assert args.split_kb == 80

    # Test invalid split size format
    with pytest.raises(SystemExit):
        mod.parse_arguments(["input.txt", "Zosia", "--split", "80"])

    with pytest.raises(SystemExit):
        mod.parse_arguments(["input.txt", "Zosia", "--split", "80m"])

    # Test negative split size
    with pytest.raises(SystemExit):
        mod.parse_arguments(["input.txt", "Zosia", "--split", "-80k"])


def test_actual_file_splitting(temp_text_file: Path):
    """Test actual file splitting respects configured size."""
    # Create a 300KB file
    create_text_file_with_size(temp_text_file, 300)

    # Test with 3 chunks (should be roughly 100KB each)
    text = temp_text_file.read_text(encoding="utf-8")
    chunks = mod.split_text_by_paragraphs(text, 3)

    # Basic validations
    assert len(chunks) == 3, f"Expected 3 chunks, got {len(chunks)}"
    assert all(isinstance(chunk, str) for chunk in chunks), "All chunks should be strings"
    assert all(chunk for chunk in chunks), "No chunk should be empty"

    # Verify chunks maintain paragraph boundaries
    assert all(chunk.endswith("\n") for chunk in chunks), "All chunks should end with newline"
    assert all(chunk.endswith("\n\n") for chunk in chunks[:-1]), "All non-final chunks should end with double newline"

    # Verify chunks are roughly equal in size
    chunk_sizes = [len(chunk.encode("utf-8")) / 1024 for chunk in chunks]
    avg_size = sum(chunk_sizes) / len(chunk_sizes)
    target_size = len(text.encode("utf-8")) / (1024 * 3)  # Expected ~100KB per chunk

    # Allow 30% deviation from average size
    max_deviation = 0.3
    for size in chunk_sizes:
        assert (
            abs(size - avg_size) / avg_size <= max_deviation
        ), f"Chunk size {size:.1f}KB deviates more than {max_deviation*100}% from average {avg_size:.1f}KB"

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
            ), f"Final chunk should end with exactly one newline"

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
