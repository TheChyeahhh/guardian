from __future__ import annotations

import os
import sys
import stat
import click
from pathlib import Path
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.rule import Rule
from rich.text import Text
from dotenv import load_dotenv

from .scorer import (
    ScoreCard, score_tests, score_docs,
    score_file_health, score_dependencies,
    build_ai_prompt, _get_commit_hash,
)
from .history import save_entry, get_last_entry, get_trend, load_history

load_dotenv()
console = Console()

HOOK_SCRIPT = """#!/bin/sh
# guardian post-commit hook
guardian scan --save --quiet 2>/dev/null || true
"""


def score_color(score: float) -> str:
    if score >= 8:
        return "green"
    if score >= 6:
        return "yellow"
    if score >= 4:
        return "orange3"
    return "red"


def draw_bar(score: float, width: int = 20) -> str:
    filled = max(1, round((score / 10.0) * width))
    return "█" * filled + "░" * (width - filled)


def run_scan(root: Path, backend: str, use_ai: bool, quiet: bool) -> ScoreCard:
    card = ScoreCard()

    card.test_coverage, card.details["tests"] = score_tests(root)
    card.documentation, card.details["docs"] = score_docs(root)
    card.file_health, card.details["files"] = score_file_health(root)
    card.dependency_hygiene, card.details["deps"] = score_dependencies(root)

    if use_ai and os.getenv("ANTHROPIC_API_KEY" if backend == "claude" else "OPENAI_API_KEY"):
        from .ai import get_architecture_score
        prompt = build_ai_prompt(root)
        try:
            score, reasoning, top_issue = get_architecture_score(prompt, backend)
            card.architecture = score
            card.details["architecture"] = f"{reasoning} | Top issue: {top_issue}"
        except Exception as e:
            card.details["architecture"] = f"AI scoring failed: {e}"
    elif use_ai:
        card.details["architecture"] = "Skipped — no API key"

    card.compute_total()
    return card


@click.group()
def main() -> None:
    """Codebase Guardian — track quality over time, detect drift before it becomes debt."""
    pass


@main.command()
@click.argument("directory", default=".", type=click.Path(exists=True, file_okay=False))
@click.option("--save", "-s", is_flag=True, default=False,
              help="Save this scan to history.")
@click.option("--no-ai", is_flag=True, default=False,
              help="Skip AI architecture scoring (faster, no API call).")
@click.option("--backend", "-b", default=None,
              type=click.Choice(["claude", "openai"], case_sensitive=False))
@click.option("--quiet", "-q", is_flag=True, default=False,
              help="Minimal output — for use in git hooks.")
def scan(directory: str, save: bool, no_ai: bool, backend: str | None, quiet: bool) -> None:
    """Scan a codebase and produce a quality scorecard."""
    selected_backend = backend or os.getenv("AI_BACKEND", "claude").lower()
    root = Path(directory).resolve()
    commit = _get_commit_hash(root)

    if not quiet:
        console.print()
        console.print(Rule("[dim]guardian[/dim]"))
        console.print(f"  [dim]Project:[/dim] {root.name}  [dim]commit:[/dim] {commit}")
        console.print()

    with console.status("[bold green]Scanning...[/bold green]", spinner="dots"):
        card = run_scan(root, selected_backend, use_ai=not no_ai, quiet=quiet)

    if save:
        save_entry(root, card, commit)

    if quiet:
        # Just print score for scripts/hooks
        print(f"guardian: {root.name} score={card.total}/10 commit={commit}")
        return

    # Full scorecard display
    color = score_color(card.total)
    bar = draw_bar(card.total)

    table = Table(box=None, pad_edge=False, show_header=True, header_style="bold dim")
    table.add_column("Dimension", width=22)
    table.add_column("Score", width=8)
    table.add_column("Bar", width=22)
    table.add_column("Details")

    dims = [
        ("Test Coverage", card.test_coverage, card.details.get("tests", "")),
        ("Documentation", card.documentation, card.details.get("docs", "")),
        ("File Health", card.file_health, card.details.get("files", "")),
        ("Dependency Hygiene", card.dependency_hygiene, card.details.get("deps", "")),
    ]
    if card.architecture is not None:
        dims.append(("Architecture (AI)", card.architecture, card.details.get("architecture", "")))

    for name, score, detail in dims:
        c = score_color(score)
        table.add_row(
            name,
            f"[{c}]{score:.1f}[/{c}]",
            f"[{c}]{draw_bar(score, 12)}[/{c}]",
            f"[dim]{detail[:60]}[/dim]",
        )

    console.print(Panel(table, title="[bold cyan]Quality Scorecard[/bold cyan]",
                        border_style="cyan", padding=(1, 2)))
    console.print()
    console.print(Panel(
        f"[bold {color}]{bar}  {card.total}/10[/bold {color}]",
        title="[dim]Overall Score[/dim]",
        border_style=color, padding=(0, 2),
    ))
    console.print()

    # Drift warning vs last scan
    last = get_last_entry(root)
    if last and not save:
        delta = card.total - last["total"]
        if delta < -1.0:
            console.print(f"  [bold red]⚠ Score dropped {abs(delta):.1f} pts since last scan "
                          f"(commit {last['commit']})[/bold red]")
        elif delta > 1.0:
            console.print(f"  [bold green]↑ Score improved {delta:.1f} pts since last scan[/bold green]")

    if save:
        console.print(f"  [dim]Saved to .guardian/history.json[/dim]")
    else:
        console.print("  [dim]Run with [bold]--save[/bold] to record this scan to history.[/dim]")
    console.print()


@main.command()
@click.argument("directory", default=".", type=click.Path(exists=True, file_okay=False))
@click.option("--last", "-n", default=10, show_default=True,
              help="Number of recent scans to show.")
def history(directory: str, last: int) -> None:
    """Show quality score history for a project."""
    root = Path(directory).resolve()
    trend = get_trend(root, last)

    if not trend:
        console.print()
        console.print("[yellow]No history found.[/yellow] Run [bold]guardian scan --save[/bold] first.")
        console.print()
        return

    console.print()
    console.print(Rule("[dim]guardian history[/dim]"))
    console.print(f"  [dim]Project:[/dim] {root.name}  [dim]Last {len(trend)} scans[/dim]")
    console.print()

    table = Table(box=None, pad_edge=False, show_header=True, header_style="bold dim")
    table.add_column("Commit", width=10)
    table.add_column("Date", width=14)
    table.add_column("Score", width=8)
    table.add_column("Trend", width=22)
    table.add_column("Δ", width=8)

    prev_score = None
    for entry in trend:
        score = entry["total"]
        color = score_color(score)
        ts = entry["timestamp"][:10]

        if prev_score is not None:
            delta = score - prev_score
            delta_str = f"[green]+{delta:.1f}[/green]" if delta > 0 else (
                f"[red]{delta:.1f}[/red]" if delta < 0 else "[dim]—[/dim]"
            )
        else:
            delta_str = "[dim]—[/dim]"

        table.add_row(
            entry["commit"],
            ts,
            f"[{color}]{score:.1f}[/{color}]",
            f"[{color}]{draw_bar(score, 14)}[/{color}]",
            delta_str,
        )
        prev_score = score

    console.print(table)
    console.print()


@main.command()
@click.argument("directory", default=".", type=click.Path(exists=True, file_okay=False))
def diff(directory: str) -> None:
    """Show what changed between the last two recorded scans."""
    root = Path(directory).resolve()
    history_data = load_history(root)

    if len(history_data) < 2:
        console.print("[yellow]Need at least 2 saved scans to diff.[/yellow]")
        console.print("Run [bold]guardian scan --save[/bold] after each commit.")
        return

    old = history_data[-2]
    new = history_data[-1]

    console.print()
    console.print(Rule("[dim]guardian diff[/dim]"))
    console.print(f"  {old['commit']} → {new['commit']}")
    console.print()

    table = Table(box=None, pad_edge=False, show_header=True, header_style="bold dim")
    table.add_column("Dimension", width=22)
    table.add_column("Before", width=8)
    table.add_column("After", width=8)
    table.add_column("Change", width=10)

    for dim in ["test_coverage", "documentation", "file_health",
                "dependency_hygiene", "architecture"]:
        old_val = old["dimensions"].get(dim)
        new_val = new["dimensions"].get(dim)
        if old_val is None and new_val is None:
            continue
        old_val = old_val or 0.0
        new_val = new_val or 0.0
        delta = new_val - old_val
        color = "green" if delta > 0 else ("red" if delta < 0 else "dim")
        label = dim.replace("_", " ").title()
        table.add_row(
            label,
            f"{old_val:.1f}",
            f"{new_val:.1f}",
            f"[{color}]{'+' if delta > 0 else ''}{delta:.1f}[/{color}]",
        )

    # Total
    delta_total = new["total"] - old["total"]
    color = score_color(new["total"])
    table.add_row("", "", "", "")
    table.add_row(
        "[bold]TOTAL[/bold]",
        f"[bold]{old['total']:.1f}[/bold]",
        f"[bold {color}]{new['total']:.1f}[/bold {color}]",
        f"[bold {'green' if delta_total >= 0 else 'red'}]"
        f"{'+' if delta_total >= 0 else ''}{delta_total:.1f}[/bold]",
    )
    console.print(table)
    console.print()


@main.command()
@click.argument("directory", default=".", type=click.Path(exists=True, file_okay=False))
def install(directory: str) -> None:
    """Install guardian as a git post-commit hook."""
    root = Path(directory).resolve()
    hooks_dir = root / ".git" / "hooks"

    if not hooks_dir.exists():
        console.print("[bold red]Error:[/bold red] No .git directory found. "
                      "Run this inside a git repository.")
        sys.exit(1)

    hook_path = hooks_dir / "post-commit"

    if hook_path.exists():
        console.print(f"[yellow]post-commit hook already exists.[/yellow]")
        if not click.confirm("  Overwrite it?"):
            console.print("[dim]Aborted.[/dim]")
            return

    hook_path.write_text(HOOK_SCRIPT, encoding="utf-8")
    hook_path.chmod(hook_path.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)

    console.print()
    console.print("[bold green]✓ Guardian installed as post-commit hook.[/bold green]")
    console.print()
    console.print("  Every commit will now silently record a quality score.")
    console.print("  View history any time with: [bold]guardian history[/bold]")
    console.print()


if __name__ == "__main__":
    main()
