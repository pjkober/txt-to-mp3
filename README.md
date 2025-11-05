# txt-to-mp3

A Python tool for converting text files to MP3 audio files using macOS text-to-speech capabilities.

## Features

- Convert text files to MP3 using macOS `say` and `afconvert`
- Support for multiple languages and voices
- Parallel processing for large files with smart chunk splitting
- Real-time progress monitoring
- Robust error handling with retries
- Automatic temporary file cleanup
- Comprehensive validation and error checks

## Formatting and Linting

Use Black for formatting and Flake8 for linting. Pre-commit hooks are provided.

```bash
python -m pip install --upgrade pip
pip install black flake8 pre-commit
pre-commit install

# Run formatters and linters
black .
flake8 .
```

Configuration:
- Black: `pyproject.toml` (line-length 120)
- Flake8: `setup.cfg` (max-line-length 120; ignores E203/W503 for Black compatibility)

