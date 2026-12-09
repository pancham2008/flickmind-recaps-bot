"""Anti-Repetition & CEO Directives Guard for @FlickMindRecaps (v3)."""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

# Hard 30-day cooldown on burned tropes & repeated titles seen in YT Studio audit
HARD_COOLDOWN_TERMS: tuple[str, ...] = (
    "one observation saves him",
    "one observation",
    "one clue saves him",
    "one question, one clue",
    "noticed one detail",
    "waiter's secret",
    "janitor who owned",
    "dating her step-mom",
    "step-mom",
    "hidden badge",
    "interrogation room",
    "timer starts ticking",
    "masked vigilante",
    "gotham",
)

STOPWORDS: set[str] = {
    "what", "when", "with", "from", "that", "this", "into", "over", "under",
    "about", "after", "before", "could", "would", "should", "there", "their",
    "they", "them", "then", "than", "just", "only", "even", "more", "most",
    "very", "here", "where", "which", "while", "shorts", "short", "movie",
    "recap", "story", "twist", "secret", "hidden", "saves", "until", "thought",
    "never", "realized", "moment", "suddenly", "everyone", "nobody",
}

SNAKE_CASE_RE = re.compile(r"\b[a-z0-9]+(?:_[a-z0-9]+)+\b")


def load_ceo_directives(repo_root: Path) -> dict[str, Any]:
    """Read optional config/ceo_directives.json pushed by youtube-empire-ceo."""
    path = repo_root / "config" / "ceo_directives.json"
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def sanitize_title(raw_title: str, fallback: str = "The Final Receipt Changed Everything #Shorts") -> str:
    """Strip snake_case pillar/slug leaks, normalize spacing, and enforce #Shorts."""
    txt = str(raw_title or "").strip()
    txt = SNAKE_CASE_RE.sub("", txt)
    txt = re.sub(r"\s{2,}", " ", txt).strip(" -|:,")
    if len(txt) < 8:
        txt = fallback
    if "#shorts" not in txt.lower():
        txt = f"{txt[:84].rstrip()} #Shorts"
    if len(txt) > 95:
        base = re.sub(r"#shorts\b", "", txt, flags=re.IGNORECASE).strip()
        txt = f"{base[:85].rstrip()} #Shorts"
    return txt


def extract_recap_entities(text: str) -> set[str]:
    tokens = re.findall(r"[a-z0-9]{3,}", str(text or "").lower())
    return {t for t in tokens if t not in STOPWORDS}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    union = a | b
    return len(a & b) / len(union) if union else 0.0


def _recent_history_items(history: list[dict[str, Any]], lookback_days: int = 30) -> list[dict[str, Any]]:
    cutoff = datetime.now(timezone.utc) - timedelta(days=lookback_days)
    recent: list[dict[str, Any]] = []
    for item in history[-60:]:
        if not isinstance(item, dict):
            continue
        pub = str(item.get("published_at") or "").strip()
        if pub:
            try:
                dt = datetime.fromisoformat(pub.replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                if dt < cutoff:
                    continue
            except Exception:
                pass
        recent.append(item)
    return recent


def validate_recap_candidate(
    candidate: dict[str, Any],
    history: list[dict[str, Any]],
    used_topics: list[str],
    directives: dict[str, Any] | None = None,
    lookback_days: int = 30,
) -> tuple[bool, str]:
    """Validate candidate recap against burned tropes, CEO bans, snake_case leaks, and 30-day history."""
    title = str(candidate.get("title") or "")
    hook = str(candidate.get("hook") or "")
    slug = str(candidate.get("topic_slug") or "")
    scenes = candidate.get("scenes") or []
    narration = " ".join(str(s.get("narration") or "") for s in scenes if isinstance(s, dict))
    combined_lower = f"{title} {hook} {slug} {narration}".lower()

    for term in HARD_COOLDOWN_TERMS:
        if term in combined_lower:
            return False, f"burned_trope:{term}"

    ceo = directives or {}
    for banned in ceo.get("banned_topics") or []:
        b_clean = str(banned or "").strip().lower()
        if len(b_clean) >= 3 and b_clean in combined_lower:
            return False, f"ceo_banned:{b_clean}"

    if SNAKE_CASE_RE.search(title):
        return False, "snake_case_title_leak"

    cand_entities = extract_recap_entities(f"{title} {slug} {hook}")
    for item in _recent_history_items(history, lookback_days=lookback_days):
        past_entities = extract_recap_entities(f"{item.get('title', '')} {item.get('topic', '')}")
        overlap = cand_entities & past_entities
        jac = _jaccard(cand_entities, past_entities)
        if len(overlap) >= 2 and jac >= 0.30:
            return False, f"history_entity_overlap:{','.join(sorted(overlap)[:4])}"
        if jac >= 0.42:
            return False, f"history_jaccard:{jac:.2f}"

    for past_slug in used_topics[-30:]:
        past_entities = extract_recap_entities(str(past_slug).replace("-", " "))
        overlap = cand_entities & past_entities
        jac = _jaccard(cand_entities, past_entities)
        if len(overlap) >= 2 and jac >= 0.35:
            return False, f"used_topic_overlap:{past_slug}"

    return True, "ok"
