"""AI news summaries via the Anthropic API. Entirely optional -- disabled
(callers get a clear "not configured" message rather than an error) unless
ANTHROPIC_API_KEY is set.
"""
from __future__ import annotations

from anthropic import Anthropic

from app.config import settings

MAX_ITEMS = 40  # keep the prompt small; older/lower-priority items are dropped


class AISummaryError(Exception):
    pass


def is_configured() -> bool:
    return bool(settings.anthropic_api_key)


def _client() -> Anthropic:
    return Anthropic(api_key=settings.anthropic_api_key)


def _format_items(items: list[dict]) -> str:
    lines = []
    for item in items[:MAX_ITEMS]:
        date = item["broadcast_date"].strftime("%d-%b-%Y") if item.get("broadcast_date") else "undated"
        lines.append(f"- [{item['tradingsymbol']}, {date}] {item.get('subject') or ''}: {item.get('description') or ''}")
    return "\n".join(lines)


def summarize_announcements(items: list[dict], scope_label: str) -> str:
    """`scope_label` describes what's being summarized (e.g. "the last 30
    days across your holdings" or "RELIANCE") and is folded into the prompt
    so the summary reads naturally regardless of scope."""
    if not is_configured():
        raise AISummaryError("AI summaries aren't configured -- set ANTHROPIC_API_KEY to enable this.")
    if not items:
        return f"No announcements for {scope_label} to summarize."

    prompt = (
        f"Summarize these NSE/BSE corporate announcements for {scope_label}. "
        "Write 3-6 short bullet points covering what's actually significant "
        "for an investor (results, dividends, M&A, board changes, regulatory "
        "action) -- skip routine procedural filings (e.g. plain meeting "
        "intimations with no other content). Group related items for the "
        "same stock together. Plain text bullets, no preamble.\n\n"
        f"{_format_items(items)}"
    )

    try:
        response = _client().messages.create(
            model=settings.anthropic_model,
            max_tokens=600,
            messages=[{"role": "user", "content": prompt}],
        )
    except Exception as exc:
        raise AISummaryError(f"AI summary request failed: {exc}") from exc

    return "".join(block.text for block in response.content if block.type == "text").strip()
