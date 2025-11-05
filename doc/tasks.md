## Tasks

- [x] 1.0 Code Quality and Style (PEP 8, formatting, lint)
  - [x] 1.1 Add Black/Flake8 config and formatting script in `README.md`
  - [x] 1.2 Ensure `txt_to_mp3.py` passes Flake8 with zero errors
  - [x] 1.3 Add pre-commit hook config for Black/Flake8
  - [x] 1.4 Enforce max line length and no unused imports

- [x] 2.0 Typing and Public API Docstrings
  - [x] 2.1 Add type hints to all public functions in `txt_to_mp3.py`
  - [x] 2.2 Add Google/NumPy-style docstrings to public functions/classes
  - [x] 2.3 Add `mypy` config and ensure `mypy` passes

- [x] 3.0 Error Handling and Exit Codes
  - [x] 3.1 Replace broad `except:` with specific exceptions
  - [x] 3.2 Propagate errors with context (operation, file, voice)
  - [x] 3.3 Standardize exit codes (0 success, non-zero failures)
  - [x] 3.4 Validate all inputs early with clear messages

- [x] 4.0 Logging and Observability
  - [x] 4.1 Replace prints with structured logging (levels: INFO/ERROR)
  - [x] 4.2 Include context (timestamp, module, operation) in logs
  - [x] 4.3 Add optional debug mode (env var) for verbose logs

- [x] 5.0 Concurrency, Performance, and Resilience
  - [x] 5.1 Add timeouts to external commands (`say`, `afconvert`)
  - [x] 5.2 Add retry with backoff for transient failures of external commands
  - [x] 5.3 Guard parallel pool size; handle pool errors gracefully
  - [x] 5.4 Ensure temporary files/dirs are cleaned up on all paths

- [x] 6.0 CLI UX and Configuration
  - [x] 6.1 Improve usage/help text; add `--help` and flags (voice/lang)
  - [x] 6.2 Validate environment dependencies (macOS, `say`, `afconvert`)
  - [x] 6.3 Add `--sequential`/`--parallel` override and chunk controls
  - [x] 6.4 Support output directory and filename templating

- [ ] 7.0 Testing
  - [x] 7.1 Add unit tests for text cleaning and splitting functions
  - [x] 7.2 Add tests for error handling and exit codes
  - [x] 7.3 Mock external commands ONLY in test env; verify command args
  - [ ] 7.4 Ensure tests are isolated and order-independent; target ≥80% coverage

- [ ] 8.0 Security and Input Sanitization
  - [ ] 8.1 Sanitize/validate inputs to avoid shell injection and control chars
  - [ ] 8.2 Do not log sensitive paths or env values
  - [ ] 8.3 Strictly avoid mocked data in dev/prod

- [ ] 9.0 Repository Hygiene and Docs
  - [ ] 9.1 Add `requirements.txt` (tools: black, flake8, mypy, pytest) and lock
  - [ ] 9.2 Update `README.md` with setup, usage, testing, formatting steps
  - [ ] 9.3 Add `CHANGELOG.md` bootstrap and conventional commits guidance

- [ ] 10.0 Automation and CI (Optional if CI present)
  - [ ] 10.1 Configure CI to run lint, type-check, tests on PRs
  - [ ] 10.2 Enforce formatting and coverage thresholds in CI
  - [ ] 10.3 Add dependency vulnerability scan job


