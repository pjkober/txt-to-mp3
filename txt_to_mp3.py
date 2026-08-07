import sys
import subprocess
import os
import re
import time
import datetime
import threading
import unicodedata
import logging
import argparse
import platform
import shutil
import tempfile
import uuid
from functools import lru_cache
from multiprocessing import Pool, cpu_count
from typing import Dict, List, Optional, Tuple, TypedDict

__all__ = [
    "TextToMP3Error",
    "ConversionError",
    "EnvironmentSetupError",
    "EnvironmentError",
    "TextToMP3Converter",
    "ProgressMonitor",
    "TempFileManager",
    "ChunkResult",
    "setup_logging",
    "get_available_voices",
    "clean_text_for_say",
    "split_text_by_paragraphs",
    "txt_to_mp3_sequential",
    "txt_to_mp3_parallel",
    "parse_arguments",
    "main",
]


# Custom Exception Classes
class TextToMP3Error(Exception):
    """Base exception class for txt_to_mp3 operations."""

    pass


class ConversionError(TextToMP3Error):
    """Raised when text-to-speech or audio conversion fails."""

    pass


class EnvironmentSetupError(TextToMP3Error):
    """Raised when system environment requirements are not met."""

    pass


# Backward compatibility alias
EnvironmentError = EnvironmentSetupError


class ChunkResult(TypedDict, total=False):
    """Result structure returned by individual text chunk processing."""

    chunk_id: int
    output_file: str
    process_time: float
    file_size: float
    success: bool
    error: str


# Configuration constants
# These are extracted configuration values used across the module. Keep
# them near the top so they are easy to find and adjust.
FILE_SIZE_THRESHOLDS = {
    "SMALL_KB": 200,  # files smaller than this are treated as small (KB)
    "DEFAULT_SPLIT_KB": 100,  # default split size for parallel processing (KB)
}

TEMP_DIR_PREFIX = "__tmp_txt_to_mp3"

LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
LOG_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

# Default timeout (seconds) for calling external commands like `say`/`afconvert`.
EXTERNAL_CMD_TIMEOUT = 0  # 0 means no timeout


class TextToMP3Converter:
    """Main class for handling text to MP3 conversion."""

    def __init__(
        self,
        input_file: str,
        voice: str,
        output_dir: str = ".",
        language: str = "pl_PL",
        timeout: float = EXTERNAL_CMD_TIMEOUT,
        retries: int = 3,
        backoff: float = 1.0,
        debug: bool = False,
        filename_template: str = "{base}_{lang}-{voice}",
    ) -> None:
        """Initialize the converter with configuration.

        Args:
            input_file: Path to input text file
            voice: Voice name to use (e.g., "Zosia (Enhanced)")
            output_dir: Directory for MP3 output files
            language: Language code (default: pl_PL)
            timeout: Command execution timeout in seconds
            retries: Number of retries for failed commands
            backoff: Backoff multiplier between retries
            debug: Enable debug logging
            filename_template: Template for output filenames

        Raises:
            EnvironmentSetupError: If system requirements not met
            ValueError: If parameters are invalid
        """
        self.input_file = os.path.abspath(input_file)
        self.voice = voice
        self.output_dir = os.path.abspath(output_dir)
        self.language = language
        self.timeout = timeout
        self.retries = retries
        self.backoff = backoff
        self.debug = debug
        self.filename_template = filename_template

        # Validate control characters first
        self._validate_control_characters()
        self._validate_path_traversal()

        self._validate_environment()
        self._validate_input()

        self.logger = logging.getLogger(__name__)
        setup_logging(debug)

        # Create output directory if it doesn't exist
        os.makedirs(self.output_dir, exist_ok=True)

    def _validate_control_characters(self) -> None:
        """Verify that string inputs contain no control characters."""
        for val, name in [
            (self.voice, "Voice"),
            (self.language, "Language"),
            (self.output_dir, "Output directory"),
            (self.filename_template, "Filename template"),
        ]:
            if any(ord(c) < 32 or ord(c) == 127 for c in val):
                raise ValueError(f"{name} contains control characters")

    def _validate_path_traversal(self) -> None:
        """Verify that the filename template is safe from path traversal."""
        if "/" in self.filename_template or "\\" in self.filename_template or ".." in self.filename_template:
            raise ValueError("Filename template contains path traversal sequences")

    def _validate_environment(self) -> None:
        """Validate system requirements.

        Raises:
            EnvironmentSetupError: If any system requirement is not met
        """
        # OS Check
        if platform.system() != "Darwin":
            raise EnvironmentSetupError("This script requires macOS")

        # Required binaries check
        for cmd in ["say", "afconvert"]:
            if not shutil.which(cmd):
                raise EnvironmentSetupError(f"Required command '{cmd}' not found")

        # Directory permissions check
        try:
            test_file = os.path.join(self.output_dir, ".permission_test")
            os.makedirs(self.output_dir, exist_ok=True)
            with open(test_file, "w") as f:
                f.write("")
            os.unlink(test_file)
        except (OSError, IOError) as e:
            raise EnvironmentSetupError(f"Output directory not writable: {e}")

    def _validate_input(self) -> None:
        """Validate input parameters and files.

        Raises:
            ValueError: If any parameter is invalid
            EnvironmentSetupError: If input file is not readable
        """
        # Input file validation
        if not os.path.exists(self.input_file):
            raise ValueError(f"Input file not found: {self.input_file}")

        if not os.path.isfile(self.input_file):
            raise ValueError(f"Not a regular file: {self.input_file}")

        try:
            with open(self.input_file, "r", encoding="utf-8") as f:
                # Try reading first line to verify file is readable
                f.readline()
        except (OSError, IOError) as e:
            raise EnvironmentSetupError(f"Input file not readable: {e}")
        except UnicodeDecodeError as e:
            raise ValueError(f"Input file not valid UTF-8: {e}")

        # File size validation
        file_size_kb = os.path.getsize(self.input_file) / 1024
        if file_size_kb == 0:
            raise ValueError("Input file is empty")

        # Parameter validation
        if not isinstance(self.timeout, (int, float)):
            raise ValueError("Timeout must be a number")

        if not isinstance(self.retries, int) or self.retries < 0:
            raise ValueError("Retries must be a non-negative integer")

        if not isinstance(self.backoff, (int, float)) or self.backoff <= 0:
            raise ValueError("Backoff must be a positive number")

        # Voice validation
        try:
            result = subprocess.run(
                ["say", "-v", "?"],
                capture_output=True,
                text=True,
                timeout=None,  # No timeout for voice list
                check=True,
            )
            voices = result.stdout.splitlines()
            matching_voices = [v for v in voices if v.startswith(self.voice)]

            if not matching_voices:
                raise ValueError(f"Voice '{self.voice}' not found")

            # Validate language if specified
            if self.language:
                if not any(self.language in v for v in matching_voices):
                    raise ValueError(f"Voice '{self.voice}' does not support language '{self.language}'")
        except subprocess.TimeoutExpired:
            raise EnvironmentSetupError("Voice validation timed out")
        except subprocess.CalledProcessError as e:
            raise EnvironmentSetupError(f"Voice validation failed: {e}")

    def convert(self) -> None:
        """Perform the text to MP3 conversion."""
        try:
            # Use existing module-level sequential function for now
            timeout_seconds = self.timeout if self.timeout and self.timeout > 0 else 0
            txt_to_mp3_sequential(
                self.input_file,
                self.voice,
                timeout_seconds=timeout_seconds,
                retries=self.retries,
                backoff_seconds=self.backoff,
                output_dir=self.output_dir,
                filename_template=self.filename_template,
            )
        except Exception as exc:
            if not isinstance(exc, TextToMP3Error):
                raise ConversionError(f"Conversion failed: {exc}") from exc
            raise

    def convert_parallel(
        self, num_chunks: Optional[int] = None, split_kb: int = FILE_SIZE_THRESHOLDS["DEFAULT_SPLIT_KB"]
    ) -> None:
        """Run the parallel conversion path using the module-level function.

        Args:
            num_chunks: Optional number of chunks to force in parallel mode
            split_kb: Size of each split in KB
        """
        try:
            timeout_seconds = self.timeout if self.timeout and self.timeout > 0 else 0
            txt_to_mp3_parallel(
                self.input_file,
                self.voice,
                timeout_seconds=timeout_seconds,
                retries=self.retries,
                backoff_seconds=self.backoff,
                force_parts=num_chunks,
                output_dir=self.output_dir,
                split_kb=split_kb,
            )
        except Exception as exc:
            if not isinstance(exc, TextToMP3Error):
                raise ConversionError(f"Parallel conversion failed: {exc}") from exc
            raise


class ProgressMonitor:
    """Thread-safe progress monitoring context manager."""

    def __init__(self, description: str, interval: float = 0.5) -> None:
        """Initialize progress monitor.

        Args:
            description: Description of the monitored operation
            interval: Update interval in seconds
        """
        self.description = description
        self.interval = interval
        self.stop_event = threading.Event()
        self.thread = None
        self.start_time = None
        self.logger = logging.getLogger(__name__)

    def __enter__(self) -> threading.Event:
        """Start progress monitoring thread.

        Returns:
            Event to signal thread termination
        """
        self.start_time = time.time()
        self.thread = threading.Thread(target=self._progress_loop)
        self.thread.daemon = True
        self.thread.start()
        return self.stop_event

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        """Stop progress monitoring thread."""
        if self.thread and self.thread.is_alive():
            self.stop_event.set()
            self.thread.join(timeout=1.0)
            if self.thread.is_alive():
                self.logger.warning("Progress monitor thread did not terminate gracefully")

    def _progress_loop(self) -> None:
        """Main progress monitoring loop."""
        try:
            while not self.stop_event.is_set():
                elapsed = time.time() - self.start_time
                print(f"  {self.description} (elapsed: {elapsed:.1f}s)...")
                self.stop_event.wait(self.interval)
        except Exception as e:
            self.logger.error(f"Progress monitor error: {e}")
            self.stop_event.set()


class TempFileManager:
    """Context manager for temporary file and directory management using stdlib tempfile."""

    def __init__(self, prefix: str = TEMP_DIR_PREFIX) -> None:
        """Initialize the temp file manager.

        Args:
            prefix: Prefix for temporary directory name
        """
        self.prefix = prefix
        self._temp_dir_obj: Optional[tempfile.TemporaryDirectory] = None
        self.temp_dir: Optional[str] = None
        self.temp_files: List[str] = []
        self.logger = logging.getLogger(__name__)

    def __enter__(self) -> "TempFileManager":
        """Create temporary directory."""
        self._temp_dir_obj = tempfile.TemporaryDirectory(prefix=f"{self.prefix}_")
        self.temp_dir = self._temp_dir_obj.name
        self.logger.debug(f"Created temporary directory: {self.temp_dir}")
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        """Clean up temporary files and directory."""
        for file_path in self.temp_files:
            try:
                if os.path.exists(file_path):
                    os.unlink(file_path)
                    self.logger.debug(f"Removed temporary file: {file_path}")
            except OSError as e:
                self.logger.warning(f"Failed to remove temporary file {file_path}: {e}")

        if self._temp_dir_obj:
            try:
                self._temp_dir_obj.cleanup()
                self.logger.debug("Cleaned up temporary directory")
            except OSError as e:
                self.logger.warning(f"Failed to remove temporary directory: {e}")

    def create_temp_file(self, suffix: str = "") -> str:
        """Create a temporary file and track it for cleanup.

        Creates an empty file in the temporary directory and returns its path.
        The file will be automatically cleaned up when the context manager exits.

        Args:
            suffix: Optional suffix for the filename, e.g., '.txt' or '.mp3'

        Returns:
            Path to the created temporary file

        Raises:
            EnvironmentSetupError: If temp directory not initialized or file creation fails
        """
        if not self.temp_dir:
            raise EnvironmentSetupError("Temporary directory not initialized")

        unique_id = uuid.uuid4().hex
        temp_path = os.path.join(self.temp_dir, f"temp_{unique_id}{suffix}")
        try:
            with open(temp_path, "w"):
                pass
        except OSError as e:
            raise EnvironmentSetupError(f"Failed to create temporary file: {e}")

        self.temp_files.append(temp_path)
        self.logger.debug(f"Created temporary file: {temp_path}")
        return temp_path


# Logging setup
def setup_logging(debug: bool) -> None:
    """Configures logging with timestamp and level, and redacts home paths."""
    level = logging.DEBUG if debug else logging.INFO

    class PathRedactingFormatter(logging.Formatter):
        """Custom formatter that replaces the user's home directory path with '~'."""

        def __init__(self, fmt: Optional[str] = None, datefmt: Optional[str] = None) -> None:
            super().__init__(fmt, datefmt)
            self.home_dir = os.path.expanduser("~")
            self.home_dir_real = os.path.realpath(self.home_dir) if self.home_dir else None

        def format(self, record: logging.LogRecord) -> str:
            msg = super().format(record)
            if self.home_dir:
                msg = msg.replace(self.home_dir, "~")
            if self.home_dir_real and self.home_dir_real != self.home_dir:
                msg = msg.replace(self.home_dir_real, "~")
            return msg

    root = logging.getLogger()
    # Remove existing handlers to avoid duplicates
    for handler in root.handlers[:]:
        root.removeHandler(handler)

    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(level)
    formatter = PathRedactingFormatter(
        fmt="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    handler.setFormatter(formatter)
    root.addHandler(handler)
    root.setLevel(level)


def _validate_inputs_safety(
    voice: str,
    language: str,
    output_dir: str,
    filename_template: str,
) -> None:
    """Validate input parameters to prevent control character injection and path traversal."""
    for val, name in [
        (voice, "Voice"),
        (language, "Language"),
        (output_dir, "Output directory"),
        (filename_template, "Filename template"),
    ]:
        if any(ord(c) < 32 or ord(c) == 127 for c in val):
            raise ValueError(f"{name} contains control characters")

    if "/" in filename_template or "\\" in filename_template or ".." in filename_template:
        raise ValueError("Filename template contains path traversal sequences")


@lru_cache(maxsize=1)
def get_available_voices() -> Dict[str, List[str]]:
    """Zwraca słownik dostępnych głosów pogrupowanych wg języka.

    Klucz: kod języka (np. 'EN'), wartość: lista nazw głosów dla danego języka.
    Wynik jest cache'owany, aby uniknąć wielokrotnego wywoływania `say -v ?`.
    """
    result = subprocess.run(["say", "-v", "?"], capture_output=True, text=True)
    voices = {}
    for line in result.stdout.split("\n"):
        line = line.strip()
        if not line or "#" not in line:
            continue

        hash_pos = line.find("#")
        if hash_pos == -1:
            continue

        voice_part = line[:hash_pos].strip()
        parts = voice_part.split()
        if len(parts) < 2:
            continue

        lang_code = parts[-1]
        if "_" not in lang_code:
            continue

        lang = lang_code.split("_")[0].upper()
        voice_name = " ".join(parts[:-1])

        if lang not in voices:
            voices[lang] = []
        voices[lang].append(voice_name)

    return voices


def _resolve_voice_and_language(language_or_voice: str) -> Tuple[str, str]:
    """Resolve voice name and language code from a language or voice string.

    Returns:
        Tuple of (voice_name, language_code)
    """
    voices = get_available_voices()

    if language_or_voice.upper() in voices:
        language = language_or_voice.upper()
        voice = voices[language][0]
        return voice, language
    elif any(language_or_voice in v for v in voices.values()):
        voice = language_or_voice
        language = get_language_code(voice, voices)
        return voice, language
    else:
        print(f"Error: Language or voice '{language_or_voice}' is not available.")
        print("Available languages and voices:")
        for lang, v in voices.items():
            print(f"{lang}: {', '.join(v)}")
        sys.exit(1)


def show_progress(file: str, stop_event: threading.Event, stage: str) -> None:
    """Wyświetla postęp rozmiaru pliku okresowo aż do ustawienia stop_event."""
    last_size = 0
    check_interval = 0.5
    while not stop_event.is_set():
        if os.path.exists(file):
            try:
                current_size = os.path.getsize(file)
                if current_size > last_size:
                    mb_size = current_size / (1024 * 1024)
                    print(f"\r -> {stage} Progress: {mb_size:.2f} MB", end="", flush=True)
                    last_size = current_size
            except OSError:
                pass
        time.sleep(check_interval)


def get_language_code(voice: str, voices: Dict[str, List[str]]) -> str:
    for lang, voice_list in voices.items():
        if voice in voice_list:
            return lang.lower()
    return "unknown"


def format_time_duration(seconds: float) -> str:
    """Formatuje czas (s) na czytelny ciąg znaków (s/m/h)."""
    if seconds < 60:
        return f"{seconds:.1f}s"
    elif seconds < 3600:
        minutes = int(seconds // 60)
        secs = seconds % 60
        return f"{minutes}m {secs:.1f}s"
    else:
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = seconds % 60
        return f"{hours}h {minutes}m {secs:.1f}s"


# Pre-kompilowany regex dla lepszej wydajności
PROBLEMATIC_CHARS_PATTERN = re.compile(r"[`\\$!]")


def find_problematic_characters(text: str) -> List[Tuple[int, str, int, str]]:
    """Wykrywa potencjalnie problematyczne znaki w tekście.

    Zwraca listę krotek: (pozycja, znak, kod_ascii, powód).
    """
    problematic_chars = []

    for match in PROBLEMATIC_CHARS_PATTERN.finditer(text):
        pos = match.start()
        char = match.group()
        if pos == 0 or text[pos - 1] != "\\":
            problematic_chars.append((pos, char, ord(char), "Shell special character"))

    for i, char in enumerate(text):
        char_code = ord(char)
        category = unicodedata.category(char)

        if category.startswith("C") and char not in "\n\r\t":
            problematic_chars.append((i, char, char_code, f"Control character ({category})"))
        elif char_code > 65535:
            problematic_chars.append((i, char, char_code, "Extended Unicode"))

    problematic_chars.sort(key=lambda x: x[0])
    return problematic_chars


def get_line_number(text: str, position: int) -> int:
    """Zwraca numer linii dla danej pozycji w tekście."""
    return text[:position].count("\n") + 1


def get_context_around_position(text: str, position: int, context_length: int = 50) -> Tuple[str, str]:
    """Zwraca skrócony kontekst (przed, po) wokół pozycji w tekście."""
    start = max(0, position - context_length)
    end = min(len(text), position + context_length)
    before = text[start:position]
    after = text[position:end]
    return before, after


# Pre-zdefiniowany słownik zamian dla lepszej wydajności
TEXT_REPLACEMENTS: Dict[str, str] = {
    '"': '"',
    '"': '"',
    """: "'",
    """: "'",
    "—": "-",
    "–": "-",
    "…": "...",
    "`": "'",
    "\u00a0": " ",
    "\u2028": "\n",
    "\u2029": "\n\n",
}


def clean_text_for_say(text: str) -> str:
    """Czyści tekst z problematycznych znaków przy zachowaniu czytelności."""
    cleaned_text = text
    for old, new in TEXT_REPLACEMENTS.items():
        if old in cleaned_text:
            cleaned_text = cleaned_text.replace(old, new)

    filtered_chars = []
    for char in cleaned_text:
        char_code = ord(char)

        if char_code < 128:
            if char_code >= 32 or char in "\n\r\t":
                filtered_chars.append(char)
        else:
            category = unicodedata.category(char)
            if category.startswith(("L", "N", "P", "Z")) or category == "Sm":
                filtered_chars.append(char)

    return "".join(filtered_chars)


def split_text_by_paragraphs(text: str, num_parts: int) -> List[str]:
    """Splits text into num_parts parts, preserving paragraph boundaries where possible.

    Each non-final part will end with exactly two newlines after trimming trailing whitespace.
    Paragraphs are kept together where possible, but may be split to achieve target sizes.
    The final part will end with exactly one newline.
    """
    if num_parts <= 1:
        return [text.rstrip() + "\n"]  # Single part always ends with one newline

    # Normalize the input text first
    text = text.strip()

    # Split text into paragraphs using double newlines as separators
    raw_paragraphs = text.split("\n\n")

    # Clean up paragraphs and ensure proper spacing
    paragraphs = [p.strip() for p in raw_paragraphs if p.strip()]

    # Handle case with no paragraphs
    if not paragraphs:
        return [text.rstrip() + "\n"]

    # Calculate target size for each part
    total_bytes = sum(len(p.encode("utf-8")) for p in paragraphs)
    target_bytes = total_bytes // num_parts

    # Initialize parts
    parts = []
    current_part = []
    current_bytes = 0

    # Helper function to finalize a part with proper endings
    def finalize_part(content: List[str], is_last: bool = False) -> str:
        if not content:
            return ""
        text = "\n\n".join(content)
        if is_last:
            return text.rstrip() + "\n"  # Final part ends with single newline
        return text.rstrip() + "\n\n"  # Other parts end with double newline

    # Distribute paragraphs into parts
    for para in paragraphs:
        para_bytes = len(para.encode("utf-8"))

        # Check if adding this paragraph would exceed target size
        if current_bytes + para_bytes > target_bytes and current_part and len(parts) < num_parts - 1:
            # Finalize current part and start new one
            parts.append(finalize_part(current_part))
            current_part = []
            current_bytes = 0

        current_part.append(para)
        current_bytes += para_bytes

    # Add any remaining content as the last part
    if current_part:
        parts.append(finalize_part(current_part, is_last=True))

    # If we need more parts, split existing parts
    while len(parts) < num_parts:
        # Find largest part to split
        largest_idx = max(range(len(parts)), key=lambda i: len(parts[i].encode("utf-8")))
        content = parts[largest_idx]

        # Split the content
        content_parts = content.strip().split("\n\n")
        if len(content_parts) == 1:
            # No paragraph breaks, split at a sensible point
            content = content_parts[0]
            mid = len(content) // 2
            # Try to split at sentence boundary near middle
            split_pos = content.rfind(". ", 0, mid + 20)
            if split_pos == -1:
                split_pos = mid
            else:
                split_pos += 2  # Include the period and space

            first_half = content[:split_pos].rstrip()
            second_half = content[split_pos:].lstrip()
        else:
            # Split at paragraph boundary
            mid = len(content_parts) // 2
            first_half = "\n\n".join(content_parts[:mid])
            second_half = "\n\n".join(content_parts[mid:])

        # Create new parts with proper endings
        is_last_part = largest_idx == len(parts) - 1
        if is_last_part:
            parts[largest_idx] = first_half.rstrip() + "\n\n"
            parts.insert(largest_idx + 1, second_half.rstrip() + "\n")
        else:
            parts[largest_idx] = first_half.rstrip() + "\n\n"
            parts.insert(largest_idx + 1, second_half.rstrip() + "\n\n")

    # Final verification of endings
    if len(parts) > 1:
        # Ensure proper endings for all parts
        for i in range(len(parts) - 1):
            if not parts[i].endswith("\n\n"):
                parts[i] = parts[i].rstrip() + "\n\n"
        if not parts[-1].endswith("\n") or parts[-1].endswith("\n\n"):
            parts[-1] = parts[-1].rstrip() + "\n"

    return parts


def ensure_environment_ready() -> None:
    """Validates that we are on macOS and required binaries are available."""
    if platform.system() != "Darwin":
        print("Error: This script requires macOS (Darwin).")
        sys.exit(1)
    if shutil.which("say") is None:
        print("Error: Required binary 'say' not found in PATH.")
        sys.exit(1)
    if shutil.which("afconvert") is None:
        print("Error: Required binary 'afconvert' not found in PATH.")
        sys.exit(1)


def run_with_retries(
    cmd: List[str],
    timeout_seconds: float,
    retries: int,
    backoff_seconds: float,
    stage: str,
) -> subprocess.CompletedProcess:
    """Runs subprocess with timeout and simple exponential backoff retries."""
    attempt = 0
    last_exc: Optional[Exception] = None
    while attempt <= retries:
        try:
            return subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                check=False,
                timeout=timeout_seconds if timeout_seconds > 0 else None,
            )
        except subprocess.TimeoutExpired as e:
            last_exc = e
            logging.warning("%s timed out (attempt %d/%d)", stage, attempt + 1, retries + 1)
        except Exception as e:
            last_exc = e
            logging.warning("%s failed (attempt %d/%d): %s", stage, attempt + 1, retries + 1, e)

        attempt += 1
        if attempt <= retries:
            time.sleep(backoff_seconds * (2 ** (attempt - 1)))

    assert last_exc is not None
    raise last_exc


def process_text_chunk(args: Tuple[str, str, str, int, str, str, float, int, float, str]) -> ChunkResult:
    """Przetwarza jeden fragment tekstu na plik MP3.

    args: (chunk_text, voice, language, chunk_id, base_name,
           temp_dir, timeout_seconds, retries, backoff_seconds, output_dir)
    Zwraca słownik z informacjami o wyniku przetwarzania.
    """
    (
        chunk_text,
        voice,
        language,
        chunk_id,
        base_name,
        temp_dir,
        timeout_seconds,
        retries,
        backoff_seconds,
        output_dir,
    ) = args

    # Nazwy plików
    temp_text_file = os.path.join(temp_dir, f"temp_text_{chunk_id}.tmp-txt")
    temp_aiff_file = os.path.join(temp_dir, f"temp_audio_{chunk_id}.aiff")
    output_mp3_file = os.path.join(output_dir, f"{base_name}_{chunk_id:02d}.mp3")

    # Verify that the output path does not escape the output directory
    abs_output_dir = os.path.abspath(output_dir)
    abs_output_mp3 = os.path.abspath(output_mp3_file)
    if not abs_output_mp3.startswith(abs_output_dir + os.sep) and abs_output_mp3 != abs_output_dir:
        raise ValueError("Output file path escapes output directory")

    process_start = time.time()

    try:
        # Zapisz tekst do pliku tymczasowego
        with open(temp_text_file, "w", encoding="utf-8") as f:
            f.write(chunk_text)

        print(f"  Chunk {chunk_id}: Processing {len(chunk_text)} characters...")

        # Generuj AIFF z progress monitoringiem
        print(f"  Chunk {chunk_id}: Generating AIFF...")
        stop_event_aiff = threading.Event()
        progress_thread_aiff = threading.Thread(
            target=show_progress, args=(temp_aiff_file, stop_event_aiff, f"Chunk {chunk_id} AIFF"), daemon=True
        )
        progress_thread_aiff.start()

        result = run_with_retries(
            ["say", "-v", voice, "-o", temp_aiff_file, "-f", temp_text_file],
            timeout_seconds,
            retries,
            backoff_seconds,
            stage=f"say (chunk {chunk_id})",
        )

        stop_event_aiff.set()
        progress_thread_aiff.join(timeout=0.5)

        if result.returncode != 0:
            raise subprocess.CalledProcessError(result.returncode, f"say (chunk {chunk_id})", stderr=result.stderr)

        # Konwertuj do MP3 z progress monitoringiem
        print(f"\n  Chunk {chunk_id}: Converting to MP3...")
        stop_event_mp3 = threading.Event()
        progress_thread_mp3 = threading.Thread(
            target=show_progress, args=(output_mp3_file, stop_event_mp3, f"Chunk {chunk_id} MP3"), daemon=True
        )
        progress_thread_mp3.start()

        result = run_with_retries(
            ["afconvert", "-f", "mp4f", "-d", "aac", temp_aiff_file, output_mp3_file],
            timeout_seconds,
            retries,
            backoff_seconds,
            stage=f"afconvert (chunk {chunk_id})",
        )

        stop_event_mp3.set()
        progress_thread_mp3.join(timeout=0.5)

        if result.returncode != 0:
            raise subprocess.CalledProcessError(
                result.returncode, f"afconvert (chunk {chunk_id})", stderr=result.stderr
            )

        # Sprawdź wynikowy plik
        if not os.path.exists(output_mp3_file) or os.path.getsize(output_mp3_file) == 0:
            raise Exception(f"MP3 file for chunk {chunk_id} was not created or is empty")

        process_time = time.time() - process_start
        file_size = os.path.getsize(output_mp3_file) / (1024 * 1024)

        print(
            f"  Chunk {chunk_id}: Completed in {format_time_duration(process_time)} -> {output_mp3_file} "
            f"({file_size:.2f} MB)"
        )

        return {
            "chunk_id": chunk_id,
            "output_file": output_mp3_file,
            "process_time": process_time,
            "file_size": file_size,
            "success": True,
        }

    except Exception as e:
        logging.error("Chunk %d failed (voice=%s, lang=%s): %s", chunk_id, voice, language, e, exc_info=True)
        return {
            "chunk_id": chunk_id,
            "error": f"Chunk {chunk_id} failed (voice={voice}, lang={language}): {e}",
            "success": False,
        }

    finally:
        # Usuń pliki tymczasowe
        for temp_file in [temp_text_file, temp_aiff_file]:
            if os.path.exists(temp_file):
                try:
                    os.remove(temp_file)
                except OSError:
                    pass


def txt_to_mp3_sequential(
    input_file: str,
    language_or_voice: str,
    *,
    timeout_seconds: float = 0,
    retries: int = 0,
    backoff_seconds: float = 0.5,
    output_dir: str = ".",
    filename_template: str = "{base}_{lang}-{voice}",
) -> None:
    """Sekwencyjne przetwarzanie dla małych plików (pełna funkcjonalność v6)."""
    total_start_time = time.time()

    if not os.path.exists(input_file):
        print(f"Error: File {input_file} does not exist.")
        sys.exit(1)

    voice, language = _resolve_voice_and_language(language_or_voice)

    # Inicjalizacja zmiennych
    stop_event_aiff = None
    stop_event_mp3 = None
    progress_thread_aiff = None
    progress_thread_mp3 = None
    temp_aiff = None
    temp_text_file = None

    try:
        _validate_inputs_safety(voice, language, output_dir, filename_template)
    except ValueError as e:
        print(f"Error: {e}")
        sys.exit(1)

    current_time = datetime.datetime.now().strftime("%H-%M-%S")
    base_name = os.path.splitext(os.path.basename(input_file))[0]
    safe_lang = language.lower()
    safe_voice = re.sub(r"[^\w\-]", "_", voice.lower())
    output_stem = filename_template.format(base=base_name, lang=safe_lang, voice=safe_voice, time=current_time)
    output_file = os.path.join(output_dir, f"{output_stem}.mp3")

    unique_id = uuid.uuid4().hex
    temp_aiff = os.path.join(output_dir, f"__temp_{unique_id}.aiff")
    temp_text_file = os.path.join(output_dir, f"__temp_text_{unique_id}.tmp-txt")

    # Verify that the output path does not escape the output directory
    abs_output_dir = os.path.abspath(output_dir)
    abs_output_file = os.path.abspath(output_file)
    if not abs_output_file.startswith(abs_output_dir + os.sep) and abs_output_file != abs_output_dir:
        print("Error: Output path escapes output directory")
        sys.exit(1)

    try:
        print(f"Reading file: {input_file}")
        file_read_start = time.time()
        try:
            with open(input_file, "r", encoding="utf-8") as file:
                original_text = file.read()
        except OSError as e:
            print(f"Error: Failed to read input file '{input_file}': {e}")
            sys.exit(1)

        file_read_time = time.time() - file_read_start

        print(f"Analyzing text ({len(original_text)} characters)...")
        analysis_start = time.time()

        # Sprawdź problematyczne znaki dla małych plików
        if len(original_text) < 50000:
            problematic_chars = find_problematic_characters(original_text)
            if problematic_chars:
                print(f"Found {len(problematic_chars)} potentially problematic characters:")
                for pos, char, code, reason in problematic_chars[:5]:
                    line_num = get_line_number(original_text, pos)
                    before, after = get_context_around_position(original_text, pos, 30)
                    print(f"  Position {pos} (line {line_num}): '{char}' (ASCII: {code}) - {reason}")
                    print(f"    Context: ...{before[-15:]}[{char}]{after[:15]}...")

                if len(problematic_chars) > 5:
                    print(f"  ... and {len(problematic_chars) - 5} more")

                print("Cleaning text...")
                text = clean_text_for_say(original_text)
                print(f"Text cleaned. New length: {len(text)} characters")
            else:
                text = original_text
                print("No problematic characters detected.")
        else:
            print("Performing basic cleaning...")
            text = clean_text_for_say(original_text)

        analysis_time = time.time() - analysis_start
        print(f"Analysis completed in {format_time_duration(analysis_time)}")

        print("Starting conversion...")

        # Generowanie pliku AIFF
        print("1st-step - Generating AIFF file...")
        aiff_start_time = time.time()

        stop_event_aiff = threading.Event()
        progress_thread_aiff = threading.Thread(
            target=show_progress, args=(temp_aiff, stop_event_aiff, "AIFF"), daemon=True
        )
        progress_thread_aiff.start()

        # Zapisz tekst do pliku tymczasowego
        with open(temp_text_file, "w", encoding="utf-8") as f:
            f.write(text)

        result = run_with_retries(
            ["say", "-v", voice, "-o", temp_aiff, "-f", temp_text_file],
            timeout_seconds,
            retries,
            backoff_seconds,
            stage="say (sequential)",
        )

        stop_event_aiff.set()
        progress_thread_aiff.join(timeout=1)

        aiff_time = time.time() - aiff_start_time

        if result.returncode != 0:
            print("\nError in 'say' command:")
            print(f"Return code: {result.returncode}")
            if result.stderr:
                print(f"Error output: {result.stderr}")
            raise subprocess.CalledProcessError(result.returncode, "say")

        if not os.path.exists(temp_aiff) or os.path.getsize(temp_aiff) == 0:
            raise Exception(f"AIFF file was not created or is empty: {temp_aiff}")

        print("\nAIFF generation completed in " + f"{format_time_duration(aiff_time)}")

        # Konwersja do MP3
        print("2nd-step - Converting AIFF to MP3...")
        mp3_start_time = time.time()

        stop_event_mp3 = threading.Event()
        progress_thread_mp3 = threading.Thread(
            target=show_progress, args=(output_file, stop_event_mp3, "MP3"), daemon=True
        )
        progress_thread_mp3.start()

        result = run_with_retries(
            ["afconvert", "-f", "mp4f", "-d", "aac", temp_aiff, output_file],
            timeout_seconds,
            retries,
            backoff_seconds,
            stage="afconvert (sequential)",
        )

        stop_event_mp3.set()
        progress_thread_mp3.join(timeout=1)

        mp3_time = time.time() - mp3_start_time

        if result.returncode != 0:
            print(f"\nError in 'afconvert': {result.stderr}")
            raise subprocess.CalledProcessError(result.returncode, "afconvert")

        print(f"MP3 conversion completed in {format_time_duration(mp3_time)}")

        # Oblicz całkowity czas
        total_time = time.time() - total_start_time
        final_size = os.path.getsize(output_file) / (1024 * 1024)

        print("\n3rd-step - Conversion completed!")
        print(f"Audio file ({final_size:.2f} MB) saved as: {output_file}")
        print("\n=== TIMING SUMMARY ===")
        print(f"File reading:     {format_time_duration(file_read_time)}")
        print(f"Text analysis:    {format_time_duration(analysis_time)}")
        print(f"AIFF generation:  {format_time_duration(aiff_time)}")
        print(f"MP3 conversion:   {format_time_duration(mp3_time)}")
        print(f"TOTAL TIME:       {format_time_duration(total_time)}")

        # Oblicz i wyświetl szybkość przetwarzania
        chars_per_second = len(original_text) / total_time
        words_estimate = len(original_text.split())
        words_per_minute = (words_estimate / total_time) * 60

        print("\n=== PERFORMANCE STATS ===")
        print(f"Characters processed: {len(original_text):,}")
        print(f"Estimated words:      {words_estimate:,}")
        print(f"Processing speed:     {chars_per_second:.0f} chars/sec")
        print(f"                      {words_per_minute:.0f} words/min")
        print()

    except subprocess.CalledProcessError as e:
        print(f"\nError during conversion: command '{e.cmd}' returned exit status {e.returncode}")
        sys.exit(1)
    except Exception as e:
        print(f"\nUnexpected error (sequential, file={input_file}, voice/lang={language_or_voice}): {e}")
        sys.exit(1)
    finally:
        # Bezpieczne zatrzymanie wątków
        if stop_event_aiff:
            stop_event_aiff.set()
        if stop_event_mp3:
            stop_event_mp3.set()

        # Poczekaj na zakończenie wątków
        if progress_thread_aiff and progress_thread_aiff.is_alive():
            progress_thread_aiff.join(timeout=0.5)
        if progress_thread_mp3 and progress_thread_mp3.is_alive():
            progress_thread_mp3.join(timeout=0.5)

        # Usuń pliki tymczasowe
        if temp_aiff and os.path.exists(temp_aiff):
            try:
                os.remove(temp_aiff)
            except OSError:
                pass

        if temp_text_file and os.path.exists(temp_text_file):
            try:
                os.remove(temp_text_file)
            except OSError:
                pass


def txt_to_mp3_parallel(
    input_file: str,
    language_or_voice: str,
    *,
    timeout_seconds: float = 0,
    retries: int = 0,
    backoff_seconds: float = 0.5,
    force_parts: Optional[int] = None,
    output_dir: str = ".",
    split_kb: int = FILE_SIZE_THRESHOLDS["DEFAULT_SPLIT_KB"],
) -> None:
    """Równoległe przetwarzanie dla większych plików."""
    total_start_time = time.time()

    if not os.path.exists(input_file):
        print(f"Error: File {input_file} does not exist.")
        sys.exit(1)

    voice, language = _resolve_voice_and_language(language_or_voice)

    try:
        _validate_inputs_safety(voice, language, output_dir, "{base}_{lang}-{voice}")
    except ValueError as e:
        print(f"Error: {e}")
        sys.exit(1)

    temp_dir_obj = None
    try:
        # Wczytaj i przeanalizuj plik
        print(f"Reading and analyzing file: {input_file}")
        file_read_start = time.time()

        try:
            with open(input_file, "r", encoding="utf-8") as file:
                original_text = file.read()
        except OSError as e:
            print(f"Error: Failed to read input file '{input_file}': {e}")
            sys.exit(1)

        file_read_time = time.time() - file_read_start
        file_size_kb = len(original_text) / 1024

        # Określ czy używać sekwencyjnego przetwarzania
        if file_size_kb < FILE_SIZE_THRESHOLDS["SMALL_KB"] and not force_parts:
            print(f"File size: {file_size_kb:.1f} KB - using sequential processing")
            return txt_to_mp3_sequential(
                input_file,
                language_or_voice,
                timeout_seconds=timeout_seconds,
                retries=retries,
                backoff_seconds=backoff_seconds,
                output_dir=output_dir,
            )

        # Oblicz liczbę części na podstawie rozmiaru pliku i zadanego rozmiaru części
        if force_parts and force_parts > 0:
            num_parts = force_parts
        else:
            split_size = split_kb
            num_parts = max(1, int(file_size_kb / split_size))
        print(f"File size: {file_size_kb:.1f} KB - splitting into {num_parts} parts")

        # Wyczyść tekst
        analysis_start = time.time()
        text = clean_text_for_say(original_text)
        analysis_time = time.time() - analysis_start

        print(f"Text analysis completed in {format_time_duration(analysis_time)}")

        # Podziel tekst
        print(f"Splitting text into {num_parts} parts...")
        split_start = time.time()
        text_chunks = split_text_by_paragraphs(text, num_parts)
        split_time = time.time() - split_start

        print(f"Text split completed in {format_time_duration(split_time)}")
        print(f"Created {len(text_chunks)} chunks:")
        for i, chunk in enumerate(text_chunks):
            print(f"  Chunk {i}: {len(chunk)} characters")

        # Przygotuj katalog tymczasowy i katalog docelowy POZA pętlą logowania chunków
        base_name = os.path.splitext(os.path.basename(input_file))[0]
        temp_dir_obj = tempfile.TemporaryDirectory(prefix=f"{TEMP_DIR_PREFIX}_")
        temp_dir = temp_dir_obj.name
        os.makedirs(output_dir, exist_ok=True)

        process_args = []
        for i, chunk in enumerate(text_chunks):
            process_args.append(
                (
                    chunk,
                    voice,
                    language,
                    i,
                    base_name,
                    temp_dir,
                    timeout_seconds,
                    retries,
                    backoff_seconds,
                    output_dir,
                )
            )

        # Uruchom równoległe przetwarzanie - max wolny przynajmniej 1 rdzeń (cpu_count() - 1)
        max_allowed_workers = max(1, cpu_count() - 1)
        max_procs = max(1, min(len(text_chunks), max_allowed_workers))
        print(f"\nStarting parallel processing with {max_procs} processes (leaving 1 CPU core free)...")
        parallel_start = time.time()

        with Pool(processes=max_procs) as pool:
            results = pool.map(process_text_chunk, process_args)

        parallel_time = time.time() - parallel_start

        # Przeanalizuj wyniki
        successful_results = [r for r in results if r.get("success")]
        failed_results = [r for r in results if not r.get("success")]

        if failed_results:
            print(f"\nERRORS occurred in {len(failed_results)} chunks:")
            for result in failed_results:
                print(f"  Chunk {result.get('chunk_id')}: {result.get('error', 'Unknown error')}")

            if len(successful_results) == 0:
                print("All chunks failed - aborting.")
                sys.exit(1)
            else:
                print(f"Continuing with {len(successful_results)} successful chunks...")

        # Podsumowanie
        total_time = time.time() - total_start_time
        total_size = sum(r.get("file_size", 0.0) for r in successful_results)

        print("\n=== PARALLEL CONVERSION COMPLETED ===")
        print(f"Successful chunks: {len(successful_results)}/{len(text_chunks)}")
        print(f"Total output size: {total_size:.2f} MB")
        print("Files created:")

        for result in sorted(successful_results, key=lambda x: x["chunk_id"]):
            print(f"  {result['output_file']} ({result['file_size']:.2f} MB)")

        print("\n=== TIMING SUMMARY ===")
        print(f"File reading:       {format_time_duration(file_read_time)}")
        print(f"Text analysis:      {format_time_duration(analysis_time)}")
        print(f"Text splitting:     {format_time_duration(split_time)}")
        print(f"Parallel processing: {format_time_duration(parallel_time)}")
        print(f"TOTAL TIME:         {format_time_duration(total_time)}")

        # Statystyki wydajności
        chars_per_second = len(original_text) / total_time
        words_estimate = len(original_text.split())
        words_per_minute = (words_estimate / total_time) * 60

        print("\n=== PERFORMANCE STATS ===")
        print(f"Characters processed: {len(original_text):,}")
        print(f"Processing speed:     {chars_per_second:.0f} chars/sec")
        print(f"                      {words_per_minute:.0f} words/min")
        print(f"Parallelization:      {len(text_chunks)} chunks, {max_procs} processes")

    except Exception as e:
        print(f"\nUnexpected error (parallel, file={input_file}, voice/lang={language_or_voice}): {e}")
        sys.exit(1)
    finally:
        if temp_dir_obj:
            try:
                temp_dir_obj.cleanup()
            except OSError:
                pass


def parse_arguments(argv=None) -> argparse.Namespace:
    """Parse and validate command line arguments.

    Args:
        argv: List of command line arguments (used for testing). If None, uses sys.argv[1:].
              When using for testing, ensure it contains ONLY the arguments for this script.

    Returns:
        Parsed command line arguments

    Raises:
        SystemExit: If argument validation fails
    """
    parser = argparse.ArgumentParser(
        prog="txt_to_mp3",  # Set explicit program name to avoid issues in tests
        description="Convert text file to MP3 using macOS 'say' and 'afconvert'",
    )
    parser.add_argument("input_file", help="Path to input .txt file")
    parser.add_argument("language_or_voice", help="Language code (e.g., EN) or voice name (e.g., Samantha)")
    parser.add_argument("--mode", choices=["auto", "sequential", "parallel"], default="auto", help="Processing mode")
    parser.add_argument("--split", type=str, help="Split size for text files (e.g., 100k or 200k). Default is 100k.")
    parser.add_argument(
        "--timeout",
        type=float,
        default=0,
        help="Timeout in seconds for external commands (0 means no timeout)",
    )
    parser.add_argument("--retries", type=int, default=3, help="Number of retries for external commands")
    parser.add_argument("--backoff", type=float, default=0.5, help="Initial backoff seconds between retries")
    parser.add_argument("--output-dir", default=".", help="Output directory for MP3 files")
    parser.add_argument(
        "--filename-template",
        default="{base}_{lang}-{voice}",
        help="Filename template for sequential output (placeholders: {base},{lang},{voice},{time})",
    )
    parser.add_argument("--debug", action="store_true", help="Enable debug logging")

    args = parser.parse_args(argv)

    # Validate numeric arguments
    if args.retries < 0:
        parser.error("Retries must be non-negative")
    if args.backoff < 0:
        parser.error("Backoff must be positive")

    # Parse split size if provided
    if args.split is not None:
        if not args.split.lower().endswith("k"):
            parser.error("Split size must be specified in KB with 'k' suffix (e.g., 100k)")
        try:
            args.split_kb = int(args.split.lower().rstrip("k"))
            if args.split_kb < 1:
                parser.error("Split size must be positive")
        except ValueError:
            parser.error("Invalid split size format. Must be a number followed by 'k' (e.g., 100k)")
    else:
        args.split_kb = FILE_SIZE_THRESHOLDS["DEFAULT_SPLIT_KB"]

    return args


def main() -> None:
    """Main entry point for the txt_to_mp3 converter.

    This function:
    1. Parses and validates command line arguments
    2. Sets up logging and environment
    3. Creates and configures the converter
    4. Handles the conversion process with proper error handling
    """
    logger = None
    try:
        # Parse arguments
        args = parse_arguments()

        # Setup environment
        setup_logging(args.debug)
        logger = logging.getLogger(__name__)
        logger.debug("Starting txt_to_mp3 conversion")

        # Create and configure converter
        converter = TextToMP3Converter(
            input_file=args.input_file,
            voice=args.language_or_voice,
            output_dir=args.output_dir,
            timeout=args.timeout,
            retries=args.retries,
            backoff=args.backoff,
            debug=args.debug,
            filename_template=args.filename_template,
        )

        # Determine processing mode
        use_sequential = (
            args.mode == "sequential" or os.path.getsize(args.input_file) < FILE_SIZE_THRESHOLDS["SMALL_KB"] * 1024
        )

        if use_sequential:
            logger.info("Using sequential processing mode")
            converter.convert()
        else:
            logger.info("Using parallel processing mode")
            converter.convert_parallel(split_kb=args.split_kb)

    except KeyboardInterrupt:
        if logger:
            logger.warning("Operation cancelled by user")
        sys.exit(130)
    except TextToMP3Error as e:
        if logger:
            logger.error(str(e))
        else:
            print(f"Error: {str(e)}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        if logger:
            logger.exception("Unexpected error occurred")
        else:
            print(f"Error: {str(e)}", file=sys.stderr)
        sys.exit(1)
    else:
        if logger:
            logger.info("\nConversion completed successfully\n\n\n")


if __name__ == "__main__":
    main()
