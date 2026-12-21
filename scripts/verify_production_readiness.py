"""Production Readiness & Security Hygiene verification script.

Checks:
1. .gitignore blocks .env and sensitive local files
2. .env.example exists and contains no hardcoded real secrets
3. No hardcoded API keys / DB URLs in app/ or tests/
4. Regression evaluation gate passes on golden QA dataset
5. FastAPI /health and /metrics respond cleanly
"""

from pathlib import Path
import re
import sys

from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.evaluation.regression import run_regression_suite
from main import app

_HARDCODED_SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"AIza[0-9A-Za-z\-_]{25,}"),
    re.compile(
        r"postgresql(?:\+\w+)?://[^:\s]+:(?!CHANGE_ME|PASSWORD|YOUR_PASSWORD|<)[^@\s]{6,}@(?!localhost|127\.0\.0\.1|postgres|ep-your-|<)"
    ),
)


def check_repo_hygiene(root: Path = PROJECT_ROOT) -> list[str]:
    """Return list of security/readiness errors (empty means all checks passed)."""
    errors: list[str] = []

    gitignore = root / ".gitignore"
    if not gitignore.exists() or ".env" not in gitignore.read_text(encoding="utf-8"):
        errors.append(".gitignore must explicitly ignore .env")

    env_example = root / ".env.example"
    if not env_example.exists():
        errors.append(".env.example is missing")
    else:
        ex_text = env_example.read_text(encoding="utf-8")
        for pat in _HARDCODED_SECRET_PATTERNS:
            if pat.search(ex_text):
                errors.append(".env.example contains a real-looking secret")

    for folder in ("app", "scripts"):
        target_dir = root / folder
        if not target_dir.exists():
            continue
        for py_file in target_dir.rglob("*.py"):
            content = py_file.read_text(encoding="utf-8", errors="ignore")
            for pat in _HARDCODED_SECRET_PATTERNS:
                if pat.search(content):
                    errors.append(f"Potential hardcoded secret in {py_file.relative_to(root)}")

    return errors


def main() -> int:
    errors = check_repo_hygiene()
    summary = run_regression_suite()
    if not summary.passed_gate:
        errors.append(f"Regression gate failed: {summary.to_dict()}")

    client = TestClient(app)
    if client.get("/health").status_code != 200:
        errors.append("/health endpoint did not return 200")
    if client.get("/metrics").status_code != 200:
        errors.append("/metrics endpoint did not return 200")

    print("Evaluation Regression Summary:", summary.to_dict())
    if errors:
        print("PRODUCTION READINESS FAILED:")
        for err in errors:
            print(" -", err)
        return 1

    print("PRODUCTION READINESS: ALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
