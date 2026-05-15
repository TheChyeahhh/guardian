# guardian

> Track codebase quality over time. Detect drift before it becomes debt.

Linters catch syntax. CI catches tests. **guardian catches the slow decline** — the gradual erosion of architecture, documentation, and structure that happens across hundreds of commits while nobody's looking.

---

## What it does

Scores your codebase across 4 dimensions (5 with AI), saves the score after each commit, and alerts you when quality drifts. Install it as a git hook and it runs silently in the background — no CI required.

---

## Scoring dimensions

| Dimension | What it measures |
| --- | --- |
| **Test Coverage** | Ratio of test files to source files |
| **Documentation** | README, .env.example, LICENSE, CI config, CHANGELOG |
| **File Health** | File size distribution, god file detection |
| **Dependency Hygiene** | Pinned versions, lockfiles present |
| **Architecture** *(AI, optional)* | Separation of concerns, naming consistency, layering |

---

## Demo

```bash
$ guardian scan

──────────────────────────────── guardian ─────────────────────────────────────
  Project: my-api  commit: a3f9b12

╭──────────────────────────── Quality Scorecard ───────────────────────────────╮
│  Dimension             Score  Bar           Details                          │
│  Test Coverage          3.0   ██████░░░░░░  12 test files / 40 source (30%)  │
│  Documentation          7.5   ███████████░  README, LICENSE, CI config       │
│  File Health            6.0   █████████░░░  3 large files (>500 lines)       │
│  Dependency Hygiene     9.0   █████████████  requirements.txt (8 pinned)     │
│  Architecture (AI)      6.5   █████████░░░  Mixed concerns in routes layer   │
╰──────────────────────────────────────────────────────────────────────────────╯

╭──────────────────────────────────────────────╮
│  ██████████░░░░░░░░░░  6.4/10               │
╰──────────────────────────────────────────────╯

  ⚠ Score dropped 1.3 pts since last scan (commit a1d4c88)
```

---

## Commands

```bash
guardian scan              # score current directory
guardian scan --save       # score and save to history
guardian scan --no-ai      # skip AI scoring (faster, no API call needed)
guardian history           # show score trend over last 10 scans
guardian history --last 30 # show last 30 scans
guardian diff              # compare last two recorded scans
guardian install           # install as git post-commit hook
```

---

## Installation

**Mac / Linux:**

```bash
git clone https://github.com/TheChyeahhh/guardian.git
cd guardian
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

**Windows:**

```bash
git clone https://github.com/TheChyeahhh/guardian.git
cd guardian
python -m venv .venv
.venv\Scripts\activate
pip install -e .
```

---

## Setup

```bash
cp .env.example .env
```

API key is **optional** — guardian works without one. It only uses AI for the Architecture dimension.

```env
ANTHROPIC_API_KEY=sk-ant-your-key-here   # optional
OPENAI_API_KEY=sk-your-key-here          # optional
AI_BACKEND=claude
```

---

## Automated git hook

```bash
cd your-project
guardian install
```

After every `git commit`, guardian silently scores your project and saves to `.guardian/history.json`. Run `guardian history` any time to see the trend.

---

## How it differs from linters

| Tool | When | What |
| --- | --- | --- |
| pylint / eslint | One-off | Syntax and style rules |
| SonarQube | CI gate | Rule-based code smells |
| CodeRabbit | Per PR | Single PR review |
| **guardian** | Every commit | Persistent quality trend over time |

---

## Requirements

- Python 3.9+
- Git
- API key optional (only needed for Architecture scoring)

---

## Future Ideas

- `guardian alert` — Slack/email notification when score drops below threshold
- Dashboard web view of quality history
- Per-team rule configuration via `.guardian.yaml`
- GitHub Actions badge showing current quality score

---

## License

MIT
