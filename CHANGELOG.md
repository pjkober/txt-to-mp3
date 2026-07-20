# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [Unreleased]

### Added
- Input validation and safety checks to prevent directory traversal and control character injection.
- Automatic path sanitization/redaction (e.g., `/Users/username` -> `~`) in logging to protect user privacy.
- GitHub Actions CI workflow to run linting, formatting, type checking, and tests on pull requests.
- Custom sandboxed `test_runner.py` to enable local test execution in restricted sandbox environments.

## [1.0.0] - 2026-07-20

### Added
- Core conversion functionality: sequentially convert text files to MP3 using macOS `say` and `afconvert`.
- Parallel conversion path using `multiprocessing.Pool` for large text files, splitting by paragraph boundaries.
- Thread-safe progress monitoring (`ProgressMonitor`) and temporary file cleanup (`TempFileManager`).
- Command Line Interface (CLI) using `argparse` with support for custom split size, timeout, and output directory settings.
- Initial unit test suite for text splitting, environment validation, and core converter execution.
- Project formatting and linting setup via `black` and `flake8` configurations.

---

## Conventional Commits Guidance

This repository uses [Conventional Commits](https://www.conventionalcommits.org/) for commit messages. Commit messages should follow this structure:

```
<type>[optional scope]: <description>

[optional body]

[optional footer(s)]
```

### Allowed Types

- `feat`: A new feature
- `fix`: A bug fix
- `docs`: Documentation only changes
- `style`: Changes that do not affect the meaning of the code (white-space, formatting, missing semi-colons, etc.)
- `refactor`: A code change that neither fixes a bug nor adds a feature
- `perf`: A code change that improves performance
- `test`: Adding missing tests or correcting existing tests
- `chore`: Changes to the build process or auxiliary tools and libraries such as documentation generation

### Examples

```
feat(security): add input sanitization for voice and directory inputs
fix(pool): handle parallel processing pool exceptions gracefully
docs(readme): add troubleshooting section for macOS dependencies
```
