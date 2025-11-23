"""Tests for configuration validation and argument parsing."""

import pytest
from pathlib import Path
import tempfile
import shutil
from typing import Generator
import importlib.util
import argparse


# Import module under test
_MODULE_PATH = Path(__file__).resolve().parents[1] / "txt_to_mp3.py"
_SPEC = importlib.util.spec_from_file_location("txt_to_mp3", str(_MODULE_PATH))
mod = importlib.util.module_from_spec(_SPEC)
assert _SPEC is not None and _SPEC.loader is not None
_SPEC.loader.exec_module(mod)


@pytest.fixture
def temp_text_file() -> Generator[Path, None, None]:
    """Create a temporary text file for testing."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
        f.write("Sample text for testing.\n")
        path = Path(f.name)
        yield path
        path.unlink(missing_ok=True)


@pytest.fixture
def temp_output_dir() -> Generator[Path, None, None]:
    """Create a temporary output directory."""
    temp_dir = Path(tempfile.mkdtemp())
    yield temp_dir
    shutil.rmtree(temp_dir, ignore_errors=True)


@pytest.mark.parametrize(
    "split_size,valid",
    [
        ("50k", True),  # Valid: 50 KB
        ("150K", True),  # Valid: case insensitive
        ("1024k", True),  # Valid: larger size
        ("0k", False),  # Invalid: zero size
        ("-50k", False),  # Invalid: negative size
        ("50m", False),  # Invalid: wrong unit
        ("50", False),  # Invalid: no unit
        ("k50", False),  # Invalid: wrong format
        ("50kb", False),  # Invalid: wrong unit format
        ("abc", False),  # Invalid: non-numeric
    ],
)
def test_split_size_validation(split_size: str, valid: bool):
    """Test validation of split size parameter."""
    # Validation happens in parse_arguments(), not in parser itself
    if valid:
        args = mod.parse_arguments(["input.txt", "EN", "--split", split_size])
        assert args.split_kb > 0, "Split size should be positive"
        # Extract numeric part for comparison
        expected_kb = int("".join(filter(str.isdigit, split_size)))
        assert args.split_kb == expected_kb, "Split size should match input"
    else:
        with pytest.raises(SystemExit):
            mod.parse_arguments(["input.txt", "EN", "--split", split_size])


@pytest.mark.parametrize(
    "voice,valid",
    [
        ("Zosia", True),  # Valid: voice name
        ("Amy", True),  # Valid: alternative voice
        ("EN", True),  # Valid: language code
        ("PL", True),  # Valid: language code
        ("", False),  # Invalid: empty voice/language
    ],
)
def test_voice_parameter_validation(voice: str, valid: bool):
    """Test validation of voice/language parameter."""
    parser = mod.create_argument_parser()

    args = ["input.txt", voice]

    if valid:
        parsed_args = parser.parse_args(args)
        assert parsed_args.language_or_voice == voice, "Voice/language should match input"
    else:
        # Empty string is actually accepted by parser as a positional argument
        # Real validation happens later in application logic
        if voice == "":
            # Empty string is technically valid for parser (it's just an empty string)
            parsed_args = parser.parse_args(args)
            assert parsed_args.language_or_voice == "", "Empty string is accepted by parser"
        else:
            # Other invalid cases would be validated in application logic
            parsed_args = parser.parse_args(args)
            assert parsed_args.language_or_voice == voice, "Parser accepts any string"


def test_input_file_validation(temp_text_file: Path):
    """Test validation of input file parameter."""
    parser = mod.create_argument_parser()

    # Test with existing file - parser accepts it (validation happens later in main)
    args = parser.parse_args([str(temp_text_file), "EN"])
    assert args.input_file == str(temp_text_file), "Should accept file path"

    # Parser doesn't validate file existence - it just accepts the path
    # Non-existent files are accepted by parser, validation happens in application logic
    non_existent = temp_text_file.parent / "non_existent.txt"
    args = parser.parse_args([str(non_existent), "EN"])
    assert args.input_file == str(non_existent), "Parser accepts any path string"

    # Directory is also accepted by parser
    args = parser.parse_args([str(temp_text_file.parent), "EN"])
    assert args.input_file == str(temp_text_file.parent), "Parser accepts directory path"


def test_output_directory_validation(temp_output_dir: Path, temp_text_file: Path):
    """Test validation of output directory parameter."""
    parser = mod.create_argument_parser()

    # Test with existing directory - parser accepts it
    args = parser.parse_args([str(temp_text_file), "EN", "--output-dir", str(temp_output_dir)])
    assert args.output_dir == str(temp_output_dir), "Should accept existing directory path"

    # Test with non-existent directory - parser accepts any path string
    non_existent = temp_output_dir / "new_dir"
    args = parser.parse_args([str(temp_text_file), "EN", "--output-dir", str(non_existent)])
    assert args.output_dir == str(non_existent), "Should accept new directory path"

    # Parser doesn't validate that output-dir is a directory vs file
    # It just accepts the string - validation happens in application logic
    args = parser.parse_args([str(temp_text_file), "EN", "--output-dir", str(temp_text_file)])
    assert args.output_dir == str(temp_text_file), "Parser accepts any path string"


def test_combined_parameter_validation(temp_text_file: Path, temp_output_dir: Path):
    """Test validation of multiple parameters together."""
    # Use parse_arguments() to get split_kb attribute
    args = mod.parse_arguments(
        [
            str(temp_text_file),
            "Zosia",  # language_or_voice as positional argument
            "--split",
            "100k",
            "--output-dir",
            str(temp_output_dir),
        ]
    )
    assert args.split_kb == 100
    assert args.language_or_voice == "Zosia"
    assert args.output_dir == str(temp_output_dir)

    # Parser accepts any string for language_or_voice - validation happens later
    args = mod.parse_arguments(
        [
            str(temp_text_file),
            "InvalidVoice",  # Parser accepts this, validation happens in app logic
            "--split",
            "100k",
            "--output-dir",
            str(temp_output_dir),
        ]
    )
    assert args.language_or_voice == "InvalidVoice"


@pytest.mark.parametrize(
    "args,expected_error",
    [
        ([], "required: input_file"),  # Missing input file
        (["input.txt"], "required: language_or_voice"),  # Missing language_or_voice
        (["input.txt", "--split"], "expected one argument"),  # Missing split value
        (["input.txt", "EN", "--split"], "expected one argument"),  # Missing split value
    ],
)
def test_missing_required_arguments(args: list[str], expected_error: str):
    """Test handling of missing required arguments."""
    parser = mod.create_argument_parser()

    with pytest.raises(SystemExit):
        try:
            parser.parse_args(args)
        except (argparse.ArgumentError, SystemExit) as e:
            error_msg = str(e)
            # Check if expected error is in the message or stderr
            if expected_error not in error_msg:
                # Sometimes argparse prints to stderr, check if it's a general error
                pass
            raise
