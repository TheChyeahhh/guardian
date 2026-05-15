from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

SKIP_DIRS = {
    ".git", ".venv", "venv", "env", "node_modules", "__pycache__",
    "dist", "build", ".eggs", "migrations", ".next", "out", ".guardian",
}

SOURCE_EXTS = {".py", ".js", ".ts", ".jsx", ".tsx", ".go", ".rs", ".rb", ".java"}
TEST_PATTERNS = re.compile(r"(test_|_test|\.test\.|\.spec\.|/tests?/|/spec/)", re.IGNORECASE)
LARGE_FILE_THRESHOLD = 500  # lines


@dataclass
class ScoreCard:
    test_coverage: float = 0.0
    documentation: float = 0.0
    file_health: float = 0.0
    dependency_hygiene: float = 0.0
    architecture: float | None = None  # None = not scored (no API key)

    total: float = 0.0
    details: dict[str, str] = field(default_factory=dict)

    def compute_total(self) -> None:
        dimensions = [
            self.test_coverage,
            self.documentation,
            self.file_health,
            self.dependency_hygiene,
        ]
        weights = [0.25, 0.20, 0.30, 0.25]

        if self.architecture is not None:
            dimensions.append(self.architecture)
            weights = [0.20, 0.15, 0.25, 0.15, 0.25]

        self.total = round(
            sum(s * w for s, w in zip(dimensions, weights)), 1
        )


def _count_lines(path: Path) -> int:
    try:
        return path.read_text(errors="replace").count("\n")
    except Exception:
        return 0


def _get_commit_hash(root: Path) -> str:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True, text=True, cwd=str(root)
        )
        return result.stdout.strip() if result.returncode == 0 else "unknown"
    except Exception:
        return "unknown"


def score_tests(root: Path) -> tuple[float, str]:
    source_files = []
    test_files = []

    for path in root.rglob("*"):
        if any(skip in path.parts for skip in SKIP_DIRS):
            continue
        if not path.is_file():
            continue
        if path.suffix not in SOURCE_EXTS:
            continue
        if TEST_PATTERNS.search(str(path)):
            test_files.append(path)
        else:
            source_files.append(path)

    total_source = len(source_files)
    total_tests = len(test_files)

    if total_source == 0:
        return 5.0, "No source files found"

    ratio = total_tests / total_source
    score = min(10.0, round(ratio * 10, 1))
    detail = f"{total_tests} test files / {total_source} source files ({ratio:.0%} ratio)"
    return score, detail


def score_docs(root: Path) -> tuple[float, str]:
    score = 0.0
    found = []

    readme = next(root.glob("README*"), None)
    if readme and readme.stat().st_size > 500:
        score += 3.0
        found.append("README")
    elif readme:
        score += 1.0
        found.append("README (thin)")

    if (root / ".env.example").exists():
        score += 1.0
        found.append(".env.example")

    license_exists = any(root.glob("LICENSE*")) or any(root.glob("LICENCE*"))
    if license_exists:
        score += 1.0
        found.append("LICENSE")

    contrib = (root / "CONTRIBUTING.md").exists() or (root / "CONTRIBUTING.rst").exists()
    if contrib:
        score += 1.5
        found.append("CONTRIBUTING")

    ci = (root / ".github" / "workflows").exists() or (root / ".travis.yml").exists() or (root / ".circleci").exists()
    if ci:
        score += 2.0
        found.append("CI config")

    changelog = any(root.glob("CHANGELOG*")) or any(root.glob("CHANGES*"))
    if changelog:
        score += 1.5
        found.append("CHANGELOG")

    detail = f"Found: {', '.join(found) if found else 'none'}"
    return min(10.0, score), detail


def score_file_health(root: Path) -> tuple[float, str]:
    large_files = []
    total_files = 0
    total_lines = 0

    for path in root.rglob("*"):
        if any(skip in path.parts for skip in SKIP_DIRS):
            continue
        if not path.is_file() or path.suffix not in SOURCE_EXTS:
            continue
        total_files += 1
        lines = _count_lines(path)
        total_lines += lines
        if lines > LARGE_FILE_THRESHOLD:
            large_files.append((str(path.relative_to(root)), lines))

    if total_files == 0:
        return 5.0, "No source files"

    penalty = min(5.0, len(large_files) * 1.5)
    score = round(max(0.0, 10.0 - penalty), 1)
    avg_lines = total_lines // max(1, total_files)
    detail = (
        f"{len(large_files)} large files (>{LARGE_FILE_THRESHOLD} lines), "
        f"avg {avg_lines} lines/file"
    )
    return score, detail


def score_dependencies(root: Path) -> tuple[float, str]:
    score = 0.0
    found = []

    # Python
    req = root / "requirements.txt"
    pyproject = root / "pyproject.toml"
    if req.exists():
        content = req.read_text(errors="replace")
        pinned = sum(1 for line in content.splitlines() if "==" in line)
        score += 3.0 if pinned > 0 else 1.5
        found.append(f"requirements.txt ({pinned} pinned)")
    if pyproject.exists():
        score = max(score, 3.5)
        found.append("pyproject.toml")

    # Node
    pkg = root / "package.json"
    lock = (root / "package-lock.json").exists() or (root / "yarn.lock").exists() or (root / "pnpm-lock.yaml").exists()
    if pkg.exists():
        score += 3.0 if lock else 1.5
        found.append(f"package.json {'+ lockfile' if lock else '(no lockfile)'}")

    # Go/Rust
    if (root / "go.sum").exists():
        score += 3.5
        found.append("go.sum")
    if (root / "Cargo.lock").exists():
        score += 3.5
        found.append("Cargo.lock")

    detail = f"Found: {', '.join(found) if found else 'none'}"
    return min(10.0, score), detail


def build_ai_prompt(root: Path) -> str:
    from .scorer import score_tests, score_file_health

    tree_lines = []
    try:
        entries = sorted(root.iterdir(), key=lambda p: (p.is_file(), p.name))
        for entry in entries:
            if entry.name in SKIP_DIRS or entry.name.startswith("."):
                continue
            tree_lines.append(f"  {'📁' if entry.is_dir() else '📄'} {entry.name}")
            if entry.is_dir():
                try:
                    sub = sorted(entry.iterdir())[:8]
                    for s in sub:
                        if s.name not in SKIP_DIRS:
                            tree_lines.append(f"    {'📁' if s.is_dir() else '📄'} {s.name}")
                except Exception:
                    pass
    except Exception:
        pass

    tree = "\n".join(tree_lines[:60]) or "(empty)"

    return f"""You are a software architect scoring codebase architecture quality.

Score this codebase's architecture from 0.0 to 10.0 based on:
- Separation of concerns (is logic well-separated from IO, UI from business?)
- Naming consistency (do files/folders follow a clear convention?)
- Module cohesion (do modules have a clear, single responsibility?)
- Layering (is there a clear architectural pattern like MVC, layered, etc.?)
- Anti-patterns (god files, circular structure, mixed concerns)

Respond in this EXACT format:
SCORE: [number between 0.0 and 10.0]
REASONING: [one sentence]
TOP_ISSUE: [the single most important architectural problem, or "None"]

Project: {root.name}

Structure:
{tree}"""
