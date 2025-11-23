"""Tests for file splitting and configuration functionality."""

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
    paragraph = "This is a test paragraph with some text. " * 20 + "\n\n"
    paragraphs_needed = int((size_kb * 1024) / len(paragraph.encode("utf-8")))

    with open(file_path, "w", encoding="utf-8") as f:
        for _ in range(paragraphs_needed):
            f.write(paragraph)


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

    # Verify content preservation
    original_normalized = "".join(text.split())
    chunks_normalized = "".join("".join(chunks).split())
    assert original_normalized == chunks_normalized, "Content not preserved after splitting"

    # Verify paragraph boundary preservation
    assert all(chunk.endswith("\n") for chunk in chunks), "All chunks should end with newline"
    assert all(chunk.endswith("\n\n") for chunk in chunks[:-1]), "All non-final chunks should end with double newline"
    assert chunks[-1].endswith("\n") and not chunks[-1].endswith("\n\n"), "Final chunk should end with single newline"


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
    # Function normalizes text (strips trailing whitespace and adds single newline)
    # So we compare normalized versions
    normalized_original = text.rstrip() + "\n"
    assert max_chunks[0] == normalized_original, "Content should be preserved (normalized) for single chunk"


def test_split_size_edge_cases(temp_text_file: Path):
    """Test splitting behavior with edge cases."""
    # Test with very small file (1KB)
    create_text_file_with_size(temp_text_file, 1)
    text = temp_text_file.read_text(encoding="utf-8")
    chunks = mod.split_text_by_paragraphs(text, 2)
    assert len(chunks) == 2, "Should still split into requested number of chunks"
    assert all(len(chunk) > 0 for chunk in chunks), "No chunk should be empty"

    # Test with requested chunks larger than paragraphs
    # Function can split paragraphs to achieve requested number of parts
    create_text_file_with_size(temp_text_file, 10)  # 10KB with few paragraphs
    text = temp_text_file.read_text(encoding="utf-8")
    num_paragraphs = text.count("\n\n") + 1
    requested_chunks = num_paragraphs + 5
    chunks = mod.split_text_by_paragraphs(text, requested_chunks)
    # Function will create the requested number of chunks by splitting paragraphs if needed
    assert len(chunks) == requested_chunks, f"Should create {requested_chunks} chunks as requested"
    assert all(len(chunk) > 0 for chunk in chunks), "No chunk should be empty"
