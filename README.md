# txt_to_mp3

![Platform](https://img.shields.io/badge/platform-macOS%20(Mac%20%2F%20MacBook)-000000?logo=apple)
![TTS Engine](https://img.shields.io/badge/TTS-Apple%20Voices%20(say)-blue)
![Python](https://img.shields.io/badge/python-3.9%2B-3776AB?logo=python&logoColor=white)
![License](https://img.shields.io/badge/license-MIT-green)

A Python CLI tool for converting UTF-8 text files (`.txt`) into `.mp3` audio files on **Apple Mac computers (MacBook, iMac, Mac mini, etc.)** using **built-in Apple macOS voices** (`say` and `afconvert`).

> [!IMPORTANT]
> **macOS Only (Apple Voices):** This tool relies on native macOS speech synthesis (`say`) and audio conversion (`afconvert`). It runs **exclusively on macOS (Darwin)** and works offline using Apple's local system voices—no cloud TTS APIs or API keys are required. Linux and Windows are not supported.

---

## Table of Contents

- [Features](#features)
- [Requirements & Apple Voices](#requirements--apple-voices)
- [Installation](#installation)
- [Usage](#usage)
  - [Examples](#examples)
  - [Options](#options)
- [Development](#development)
  - [Code Quality, Linting & Formatting](#code-quality-linting--formatting)
  - [Testing](#testing)
- [Changelog](#changelog)
- [License](#license)

---

## Features

- **Native Apple Voices (macOS TTS)**: Converts text to speech using built-in and downloaded Apple voices via `say` and `afconvert`.
- **Parallel Processing**: Automatically splits larger files along paragraph boundaries and processes chunks concurrently across multiple CPU cores.
- **CPU Load Management**: Limits worker processes to `max(1, cpu_count() - 1)` to keep one CPU core free for other applications.
- **Smart Text Sanitization**: Cleans problematic symbols and Unicode characters before TTS synthesis.
- **Security Checkpoints**: Validates inputs to prevent directory traversal and control-character injection.
- **Privacy-Aware Logging**: Automatically redacts home directory paths (e.g., `/Users/username` → `~`) in logs.
- **Progress Monitoring**: Real-time, thread-safe terminal progress bars.
- **Resilient Execution**: Configurable subprocess timeouts and automatic exponential-backoff retries for system calls.

---

## Requirements & Apple Voices

- **Hardware / OS**: Apple Mac (MacBook, iMac, Mac mini, Mac Studio) running **macOS (Darwin)**.
- **Python**: Python `3.9+`.

### Listing Available Apple Voices

Run the following command in Terminal on your Mac to list all Apple voices currently installed on your system:

```bash
say -v ?
```

### Installing Additional or Enhanced Apple Voices

You can download more languages and higher-quality voices (**Enhanced** / **Premium**):

1. Open **System Settings** on your Mac.
2. Go to **Accessibility** → **Spoken Content** → **System Voice** → **Manage Voices...**.
3. Download the desired voices (for example, `Zosia (Enhanced)` for Polish or `Samantha (Enhanced)` for English).

> [!TIP]
> If a voice name contains spaces or parentheses (such as `"Zosia (Enhanced)"`), wrap it in quotes when passing it to `txt_to_mp3.py`.

---

## Installation

1. Clone the repository and navigate to the project directory:
   ```bash
   git clone <repository-url>
   cd txt-to-mp3
   ```
2. Install Python dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Set up pre-commit hooks (optional, recommended for contributors):
   ```bash
   pre-commit install
   ```

---

## Usage

```bash
python txt_to_mp3.py <input_file> <language_or_voice> [options]
```

### Examples

Convert a short text file using the Apple Polish voice `Zosia`:
```bash
python txt_to_mp3.py sample.txt Zosia --output-dir ./output
```

Convert using an enhanced Apple voice (quoted because of spaces):
```bash
python txt_to_mp3.py sample.txt "Zosia (Enhanced)" --output-dir ./output
```

Convert using a language code instead of a specific voice name (picks the first available Apple voice for that language):
```bash
python txt_to_mp3.py sample.txt PL --output-dir ./output
```

Convert a large text file in parallel mode (split into ~150KB chunks):
```bash
python txt_to_mp3.py book.txt Samantha --mode parallel --split 150k --output-dir ./output
```

### Options

| Option / Argument | Description | Default |
| --- | --- | --- |
| `input_file` | Path to the input `.txt` file (must be valid UTF-8). | *Required* |
| `language_or_voice` | Apple voice name (e.g., `Samantha`, `Zosia`, `"Zosia (Enhanced)"`) or language code (e.g., `EN`, `PL`). | *Required* |
| `--mode` | Processing mode: `auto`, `sequential`, or `parallel`. | `auto` |
| `--split` | Target chunk size in KB for parallel mode (e.g., `100k`, `200k`). | `100k` |
| `--timeout` | Timeout in seconds for individual external commands (`0` = no timeout). | `0` |
| `--retries` | Number of retries for failed commands. | `3` |
| `--backoff` | Initial exponential backoff multiplier in seconds. | `0.5` |
| `--output-dir` | Output directory for generated `.mp3` files. | `.` |
| `--filename-template` | Output filename template for sequential mode (`{base}`, `{lang}`, `{voice}`, `{time}`). | `{base}_{lang}-{voice}` |
| `--debug` | Enable verbose debug logging output. | `False` |

---

## Development

### Code Quality, Linting & Formatting

Use `black`, `flake8`, and `mypy` to maintain formatting, style, and type safety:

```bash
# Format
black .

# Lint
flake8 .

# Type check
mypy .
```

Configuration details:
- Black is configured in [pyproject.toml](pyproject.toml) (120-character line length).
- Flake8 is configured in [setup.cfg](setup.cfg) (120-character line length, compatible with Black).

### Testing

The test suite is located in the `test/` directory. To run all tests locally (including restricted environments where Pyenv or Homebrew dynamic libraries may be unavailable):

```bash
python test_runner.py
```

---

## Changelog

See [CHANGELOG.md](CHANGELOG.md) for a history of notable changes.

---

## License

This project is licensed under the MIT License — see the [LICENSE](LICENSE) file for details.
