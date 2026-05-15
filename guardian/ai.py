from __future__ import annotations

import os
import re


def score_architecture_claude(prompt: str) -> tuple[float, str, str]:
    import anthropic
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    msg = client.messages.create(
        model="claude-opus-4-7",
        max_tokens=256,
        messages=[{"role": "user", "content": prompt}],
    )
    return _parse_response(msg.content[0].text)


def score_architecture_openai(prompt: str) -> tuple[float, str, str]:
    from openai import OpenAI
    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
    response = client.chat.completions.create(
        model="gpt-4o",
        messages=[{"role": "user", "content": prompt}],
        max_tokens=256,
        temperature=0.1,
    )
    return _parse_response(response.choices[0].message.content)


def _parse_response(text: str) -> tuple[float, str, str]:
    """Parse SCORE / REASONING / TOP_ISSUE from AI response."""
    score = 5.0
    reasoning = "Could not parse"
    top_issue = "Unknown"

    m = re.search(r"SCORE:\s*([0-9.]+)", text)
    if m:
        score = min(10.0, max(0.0, float(m.group(1))))

    m = re.search(r"REASONING:\s*(.+?)(?:\n|TOP_ISSUE|$)", text, re.DOTALL)
    if m:
        reasoning = m.group(1).strip()

    m = re.search(r"TOP_ISSUE:\s*(.+?)$", text, re.MULTILINE)
    if m:
        top_issue = m.group(1).strip()

    return score, reasoning, top_issue


def get_architecture_score(prompt: str, backend: str) -> tuple[float, str, str]:
    if backend == "openai":
        return score_architecture_openai(prompt)
    return score_architecture_claude(prompt)
