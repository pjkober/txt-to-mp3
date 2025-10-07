# txt-to-mp3
A Python script for creating .mp3 files from .txt file. Its splite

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

