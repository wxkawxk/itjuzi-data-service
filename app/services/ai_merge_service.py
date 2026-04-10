import time
from typing import Optional

import requests

from app.core.config import settings


def _fallback_append(old_text: str, new_text: str, source_date: Optional[str] = None) -> str:
    separator = "\n\n---\n"
    if source_date:
        separator += f"{source_date} update:\n"
    return f"{old_text}{separator}{new_text}"


def _call_merge_model(prompt: str) -> str | None:
    if not settings.OPENROUTER_API_KEY:
        return None

    headers = {
        "Authorization": f"Bearer {settings.OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": settings.AI_MODEL_FAST,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.2,
    }

    for attempt in range(3):
        try:
            response = requests.post(
                f"{settings.OPENROUTER_BASE_URL.rstrip('/')}/chat/completions",
                headers=headers,
                json=payload,
                timeout=60,
            )
            response.raise_for_status()
            result = response.json()
            return result["choices"][0]["message"]["content"].strip()
        except Exception:
            if attempt < 2:
                time.sleep(2)
    return None


def merge_text_fields(
    name: str,
    field_name: str,
    old_text: str,
    new_text: str,
    source_date: Optional[str] = None,
) -> str:
    if not old_text:
        return new_text
    if not new_text:
        return old_text
    if old_text.strip() == new_text.strip():
        return old_text

    field_display = {
        "description": "company description",
        "business": "business summary",
        "founder_background": "founder background",
        "resume_summary": "candidate profile",
    }.get(field_name, field_name)

    prompt = f"""Merge two text versions about {name}'s {field_display}.

Existing:
{old_text}

New:
{new_text}

Rules:
1. If both describe the same facts, produce one cleaner and fuller version.
2. Keep all useful details and remove duplication.
3. If they describe different time periods or clearly different facts, keep the existing text and append the new text after a separator.
4. Return merged text only."""

    merged = _call_merge_model(prompt)
    return merged or _fallback_append(old_text, new_text, source_date)


def merge_candidate_bio(
    name: str,
    old_bio: str,
    new_bio: str,
    source_date: Optional[str] = None,
) -> str:
    if not old_bio:
        return new_bio
    if not new_bio:
        return old_bio
    if old_bio.strip() == new_bio.strip():
        return old_bio

    prompt = f"""Merge two profile texts for the same person: {name}.

Existing profile:
{old_bio}

New profile:
{new_bio}

Rules:
1. If they are about the same person and overlapping periods, merge into a cleaner timeline.
2. Preserve more complete work and education details.
3. If the new text adds a different stage or clearly new facts, append instead of overwriting.
4. Return merged profile text only."""

    merged = _call_merge_model(prompt)
    return merged or _fallback_append(old_bio, new_bio, source_date)
