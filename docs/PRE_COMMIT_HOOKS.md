# Pre-commit Hooks

This project uses pre-commit hooks for code quality and security.

## Setup (one-time)

```bash
make install-hooks
```

This installs pre-commit (if needed) and configures git hooks.

## What Runs Automatically

### On every commit

- File hygiene (trailing whitespace, EOF newline, large files)
- Syntax validation (Python AST, TOML, YAML, JSON)
- Secret detection via [gitleaks](https://github.com/gitleaks/gitleaks) (API keys, passwords, tokens)
- Ruff linting with auto-fix
- Ruff formatting
- Cleanup of `__pycache__` and `.pyc` files
- All tests

### On push

- Full test suite with 80% coverage requirement

## Manual Commands

```bash
pre-commit run --all-files  # Run all hooks on all files
make hooks-update           # Update hook versions
```

## Hook Versions

Pre-commit hooks are version-pinned in `.pre-commit-config.yaml`:

- **Gitleaks**: `v8.30.0` (latest stable)
- **Ruff**: `v0.14.13` (matches dev dependencies in `backend/pyproject.toml`)
- **Pre-commit hooks**: `v6.0.0`

To update all hooks to their latest versions:

```bash
make hooks-update
pre-commit run --all-files  # Test before committing
```

## Handling False Positives (gitleaks)

### Inline suppression

Add comment to the line:

```python
API_KEY = "sk_test_example_key"  # gitleaks:allow
```

### Persistent exclusion

Add fingerprint to `.gitleaksignore`:

```
# Format: commit:file:rule:line
abc123:config/example.yml:generic-api-key:42
```

Run `gitleaks git --verbose` to see fingerprints for findings.

## Bypass Hooks (use sparingly)

```bash
git commit --no-verify -m "WIP: work in progress"
```
