"""Generate 9-Skill + Kallaway Storytelling 42-48s Face-Locked Thriller Recaps for @FlickMindRecaps."""

from __future__ import annotations

import random
from typing import Any

from src.llm_router import call_llm_json
from src.utils import get_logger

logger = get_logger("recap_script")

import re

_BANNED_YESNO_RE = re.compile(r"(?:comment\s+)?(?:yes\s*(?:or|/|,)\s*no(?:\s+and\s+subscribe)?[?!.]*)", re.IGNORECASE)
def _strip_yesno(text: str) -> str:
    s = _BANNED_YESNO_RE.sub("", str(text or "")).strip()
    return re.sub(r"\s{2,}", " ", s).strip(" ,")

RECAP_PILLARS: dict[str, str] = {
    "delivery_mystery": "A night-shift delivery driver or courier notices a bizarre clue on a receipt or package that uncovers a gripping thriller twist.",
    "locked_room_thriller": "Two strangers trapped in an elevator, vault, or snowed-in cabin realize one of them is hiding a shocking secret.",
    "hidden_identity_drama": "An underestimated waiter, janitor, or quiet passenger turns out to be the exact person the arrogant villain fears most.",
    "clever_revenge_twist": "A calm, brilliant protagonist outsmarts a greedy boss, landlord, or scammer using one tiny unnoticed detail.",
    "survival_mindgame": "A high-stakes 60-second psychological test or interview where only one clever observation saves the hero.",
}

SYSTEM_PROMPT = """You are an elite viral Movie-Recap YouTube Shorts writer (like @MovieAnalyst) for @FlickMindRecaps (USA/Global audience).
Follow the EXACT Short-Form Storytelling Framework (zero fluff, simple punchy words, addictive movie-recap pacing):

CHARACTER CONSISTENCY LOCK (MANDATORY):
- "hero_character": Exact adult main character portrait description (age 24-38, exact hair, face, outfit).
- "side_character": Exact adult side character portrait description (age 30-55, exact hair, glasses/beard, outfit).
- "setting_bible": Consistent movie location, color grading, and lighting.

MANDATORY 6-SCENE STRUCTURE (105-128 spoken words total, ~42-48 seconds):
- "hook" (Four S's: Subject in line 1, clear Stakes, Simple words, Superclear): 9-14 word movie-recap hook.
- Scene 1 (LOCK-IN ZONE): Establish why the stakes are massive so viewers lock in immediately.
- Scene 2 & Scene 3 (BODY BLOCK 1 — Tension Hit #1): First sharp conflict or clue.
- Scene 4 (20-25s REHOOK — Attention Reset): 1 clean contrast pivot ("He thought he had won—until he noticed one detail...") to reset attention.
- Scene 5 & Scene 6 (BODY BLOCK 2 — Tension Hit #2): High-stakes turn right into the final reveal.
- "final_twist" (DIRECT 1-LINE TWIST + CTA — NO slow summary): Shocking reveal + ONE sharp, story-specific question (STRICTLY NEVER say "yes or no" or "comment yes or no and subscribe").

CAPTIONS THAT CONVERT:
- "description": 1 bonus "Did you notice this detail?" film note not spoken in the video + 5 hashtags.
- "pinned_comment": 1 short debate/rating comment with 1 emoji to post immediately after upload.

Output STRICT JSON with these exact keys:
{
  "title": "Addictive movie-recap title under 56 chars + 1 emoji + #Shorts",
  "hero_character": "Exact consistent portrait description of the main character",
  "side_character": "Exact consistent portrait description of the side character",
  "setting_bible": "Exact consistent location, color grading, and cinematic lighting",
  "hook": "Four S's 2-second movie-recap hook (9-14 words)",
  "scenes": [
    {
      "role": "lock_in | body_1 | rehook | body_2",
      "narration": "Fast, punchy movie-recap sentence (14-18 words)",
      "has_side_character": true,
      "scene_action": "Exact camera shot, character emotion, and action inside the setting"
    }
  ],
  "final_twist": "Shocking plot twist reveal + genuine story-specific question, NO yes-or-no (15-22 words)",
  "description": "Bonus hidden-detail note + 5 hashtags",
  "pinned_comment": "Short engaging 1-line comment with 1 emoji",
  "tags": ["movie recap", "story recap", "thriller shorts", "plot twist", "cinema", "shorts"],
  "topic_slug": "short-unique-kebab-slug"
}

Provide EXACTLY 6 scenes in "scenes". Strictly 100% advertiser-friendly (NO gore, NO children in danger).
"""


def choose_pillar_80_20(history: list[dict[str, Any]] | None = None, preferred_pillar: str | None = None) -> str:
    if preferred_pillar in RECAP_PILLARS:
        return preferred_pillar
    if history and random.random() < 0.80:
        scores: dict[str, list[float]] = {}
        for item in history:
            p = item.get("pillar")
            v = item.get("views")
            if p in RECAP_PILLARS and isinstance(v, (int, float)) and v > 0:
                scores.setdefault(p, []).append(float(v))
        if scores:
            best = max(scores.items(), key=lambda kv: sum(kv[1]) / len(kv[1]))[0]
            logger.info("80/20 Analytics selected winning recap pillar: %s", best)
            return best
    return random.choice(list(RECAP_PILLARS.keys()))



def get_ceo_radar_hint() -> str:
    """Reads Master Empire CEO v6.0 directives & 8-Niche Competitor Radar angle (crash-safe)."""
    try:
        import json as _json
        from pathlib import Path as _Path
        p = _Path("config/ceo_directives.json")
        if not p.exists():
            return ""
        d = _json.loads(p.read_text(encoding="utf-8"))
        parts: list[str] = []
        angle = str((d.get("radar_opportunity") or {}).get("recommended_angle") or "").strip()
        if angle:
            parts.append(f"TRENDING NICHE DEMAND (100% original fictional recap, NEVER copy): {angle}")
        winners = [str(w) for w in (d.get("winner_hooks") or [])[-3:] if w]
        if winners:
            parts.append("PROVEN WINNER HOOKS TO EMULATE: " + " | ".join(winners))
        avoids = [str(a) for a in (d.get("avoid_lessons") or [])[-3:] if a]
        if avoids:
            parts.append("AVOID: " + " | ".join(avoids))
        return ("\n" + "\n".join(parts)) if parts else ""
    except Exception:
        return ""


def generate_recap_story(
    used_topics: list[str],
    preferred_pillar: str | None = None,
    history: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    pillar = choose_pillar_80_20(history, preferred_pillar)
    recent = ", ".join(used_topics[-25:]) if used_topics else "none yet"
    user_prompt = (
        f"Pillar: {pillar} — {RECAP_PILLARS[pillar]}\n"
        f"Already used topics (DO NOT repeat): {recent}\n"
        "Apply Four S's Hook -> Lock-In Zone -> Body Block 1 -> 20s Rehook -> Body Block 2 -> Twist + Direct CTA."
        + get_ceo_radar_hint()
    )
    data = call_llm_json(SYSTEM_PROMPT, user_prompt, temperature=0.82, max_tokens=2800, tag="recap_script")
    scenes = data.get("scenes") or []
    if len(scenes) < 6:
        raise ValueError(f"Expected 6 recap scenes, got {len(scenes)}")
    data["scenes"] = scenes[:6]
    data["pillar"] = pillar
    if "#Shorts" not in str(data.get("title", "")):
        data["title"] = f"{str(data.get('title', 'He Noticed One Detail')).strip()[:85]} #Shorts"
    logger.info("Generated 9-skill FlickMind recap [%s]: %s", pillar, data["title"])
    return data
