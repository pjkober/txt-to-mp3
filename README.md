# txt_to_mp3

A Python tool for converting text files to MP3 audio files using macOS text-to-speech capabilities.

## Features

- **macOS TTS Engine**: Convert text files to audio using macOS `say` and `afconvert`.
- **Parallel Processing**: Automatically split larger files by paragraph boundaries and process them concurrently using multiple CPU cores.
- **CPU Load Management**: Automatically limits worker processes to `max(1, cpu_count() - 1)` to leave 1 CPU core free for other applications.
- **Smart Text Sanitization**: Clean text of problematic symbols and unicode characters before TTS generation.
- **Security Checkpoints**: Input sanitization to prevent directory traversal and control character injection.
- **Logging Path Redaction**: Automatic sanitization of logs to replace absolute user directories with `~` for privacy.
- **Progress Monitoring**: Real-time thread-safe terminal progress bars.
- **Robust Resilience**: Subprocess timeouts and automatic exponential backoff retries for system calls.

---

## Setup & Prerequisites

This tool requires **macOS (Darwin)**.

1. Ensure Python 3.9+ is installed.
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Set up pre-commit hooks (optional but recommended):
   ```bash
   pre-commit install
   ```

---

## Usage

Run the script from the command line:

```bash
python txt_to_mp3.py <input_file> <language_or_voice> [options]
```

### Examples

Convert a short text file using the Polish voice "Zosia":
```bash
python txt_to_mp3.py sample.txt Zosia --output-dir ./output
```

Convert a large text file using parallel chunking (split into ~150KB parts):
```bash
python txt_to_mp3.py book.txt Samantha --mode parallel --split 150k --output-dir ./output
```

### Options

- `input_file`: Path to the input `.txt` file (must be valid UTF-8).
- `language_or_voice`: Voice name (e.g. `Samantha`, `Zosia`) or language prefix (e.g. `EN`, `PL`).
- `--mode`: Processing mode (`auto`, `sequential`, or `parallel`). Defaults to `auto`.
- `--split`: Target split size in KB for parallel mode (e.g., `100k`, `200k`). Defaults to `100k`.
- `--timeout`: Timeout in seconds for individual external commands (defaults to `0` / no timeout).
- `--retries`: Number of retries for failed commands (defaults to `3`).
- `--backoff`: Initial backoff multiplier in seconds (defaults to `0.5`).
- `--output-dir`: Output folder for converted audio (defaults to current folder `.`).
- `--filename-template`: Template for sequential file names (defaults to `{base}_{lang}-{voice}`).
- `--debug`: Enable verbose debug logging output.

---

## Code Quality, Linting, & Formatting

### Run Formatters & Linters

Use `black` to format the code and `flake8` to run style linting:

```bash
# Format
black .

# Lint
flake8 .

# Type Check
mypy .
```

Configuration details:
- Black is configured in [pyproject.toml](pyproject.toml) (120 character limit).
- Flake8 is configured in [setup.cfg](setup.cfg) (120 character limit, overrides compatibilities with Black).

---

## Testing

The test suite is located in the `test/` directory.

To run all tests locally (especially in restricted sandbox environments where Pyenv interpreter and homebrew libraries may be blocked):

```bash
python test_runner.py
```

This test runner runs all unittest cases and pytest-style parameterized/fixture tests without needing external homebrew dynamic libraries.
