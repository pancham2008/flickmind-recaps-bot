"""Generate v3 Anti-Repetition & Anti-AI-Slop Face-Locked Thriller Recaps for @FlickMindRecaps."""

from __future__ import annotations

import random
from typing import Any

from src.anti_repetition import HARD_COOLDOWN_TERMS, sanitize_title
from src.llm_router import call_llm_json
from src.utils import get_logger

logger = get_logger("recap_script")

RECAP_PILLARS: dict[str, str] = {
    "delivery_mystery": "A night-shift courier, antique appraiser, or hotel concierge spots a bizarre discrepancy on a manifest, keycard, or parcel that unravels a high-stakes conspiracy.",
    "locked_room_thriller": "Two strangers trapped in a stalled mountain cable car, bank vault, or overnight sleeper train realize one of them engineered the lockdown.",
    "hidden_identity_drama": "An underestimated translator, auction bidder, or quiet train passenger turns out to be the exact investigator or witness the arrogant antagonist tried to erase.",
    "clever_revenge_twist": "A calm, methodical protagonist outsmarts a corrupt art dealer, corporate fraudster, or landlord using an airtight legal or physical trap.",
    "survival_mindgame": "A high-stakes timed negotiation, rigged auction, or psychological wager where the protagonist flips the rules in the final 10 seconds using a concrete physical prop.",
}

SYSTEM_PROMPT = """You are an elite viral Movie-Recap YouTube Shorts writer for @FlickMindRecaps (USA/Global audience).
Follow the EXACT Short-Form Storytelling Framework (zero fluff, simple punchy words, addictive movie-recap pacing):

HUMAN AUTHORSHIP & ANTI-AI-SLOP RULES (MANDATORY):
- Ground the plot in ONE concrete physical prop or verifiable detail (e.g., a mismatched serial number, a cold teacup, a delayed elevator chime, an inverted timestamp, a forged signature).
- NEVER reuse generic titles like "One Observation Saves Him", "One Clue Saves Him", or "He Noticed One Detail". Every title must name the SPECIFIC concrete twist or setting.
- NEVER use lazy boilerplate transitions like "He thought he had won—until he noticed one detail...". Use specific plot actions instead.
- STRICTLY match the assigned LEAD & SIDE CHARACTER casting briefs provided in the user prompt so every video features a fresh, distinct cast and wardrobe.
- NEVER include raw snake_case identifiers in the title or narration.

CHARACTER CONSISTENCY LOCK (MANDATORY):
- "hero_character": Exact adult main character portrait description matching the assigned lead brief.
- "side_character": Exact adult side character portrait description matching the assigned side brief.
- "setting_bible": Consistent movie location, time of day, and physical props (vary settings — sunlit museum, luxury train, auction hall, rainy ferry, rooftop conservatory, etc.; AVOID generic dark interrogation rooms).

MANDATORY 6-SCENE STRUCTURE (105-128 spoken words total, ~42-48 seconds):
- "hook" (Four S's: Subject in line 1, clear Stakes, Simple words, Superclear): 9-14 word movie-recap hook.
- Scene 1 (LOCK-IN ZONE): Establish why the stakes are massive so viewers lock in immediately.
- Scene 2 & Scene 3 (BODY BLOCK 1 — Tension Hit #1): First sharp conflict or physical clue.
- Scene 4 (20-25s REHOOK — Attention Reset): Sharp concrete plot reversal introducing the hidden proof.
- Scene 5 & Scene 6 (BODY BLOCK 2 — Tension Hit #2): High-stakes turn right into the final reveal.
- "final_twist" (DIRECT 1-LINE TWIST + CTA — NO slow summary): Shocking reveal + effortless YES/NO or 1-to-10 comment question & subscribe CTA.

CAPTIONS THAT CONVERT:
- "description": 1 bonus "Did you notice this detail?" film note not spoken in the video + 5 hashtags.
- "pinned_comment": 1 short debate/rating comment with 1 emoji to post immediately after upload.

Output STRICT JSON with these exact keys:
{
  "title": "Specific curiosity-gap movie-recap title under 56 chars + 1 emoji + #Shorts",
  "hero_character": "Exact consistent portrait description of the main character",
  "side_character": "Exact consistent portrait description of the side character",
  "setting_bible": "Exact consistent location, lighting, and physical environment",
  "hook": "Four S's 2-second movie-recap hook (9-14 words)",
  "scenes": [
    {
      "role": "lock_in | body_1 | rehook | body_2",
      "narration": "Fast, punchy movie-recap sentence (14-18 words)",
      "has_side_character": true,
      "scene_action": "Exact camera shot, character emotion, and physical action inside the setting"
    }
  ],
  "final_twist": "Shocking plot twist reveal + short comment question & subscribe CTA (15-22 words)",
  "description": "Bonus hidden-detail note + 5 hashtags",
  "pinned_comment": "Short engaging 1-line comment with 1 emoji",
  "tags": ["movie recap", "story recap", "thriller shorts", "plot twist", "cinema", "shorts"],
  "topic_slug": "short-unique-kebab-slug"
}

Provide EXACTLY 6 scenes in "scenes". Strictly 100% advertiser-friendly (NO gore, NO children in danger).
"""


def choose_pillar_rotated(
    history: list[dict[str, Any]] | None = None,
    preferred_pillar: str | None = None,
    exclude_pillars: set[str] | None = None,
) -> str:
    """Balanced pillar rotation: NEVER repeats consecutive pillars and blocks single-pillar lock-in."""
    all_pillars = list(RECAP_PILLARS.keys())
    if preferred_pillar in RECAP_PILLARS and (not exclude_pillars or preferred_pillar not in exclude_pillars):
        return preferred_pillar

    blocked = set(exclude_pillars or set())
    recent_pillars: list[str] = []
    if history:
        for item in history[-4:]:
            if isinstance(item, dict) and item.get("pillar") in RECAP_PILLARS:
                recent_pillars.append(str(item["pillar"]))

    if recent_pillars:
        blocked.add(recent_pillars[-1])
    for p in all_pillars:
        if recent_pillars.count(p) >= 2:
            blocked.add(p)

    eligible = [p for p in all_pillars if p not in blocked]
    if not eligible:
        eligible = [p for p in all_pillars if not recent_pillars or p != recent_pillars[-1]] or all_pillars

    if history and len(eligible) > 1 and random.random() < 0.60:
        scores: dict[str, list[float]] = {}
        for item in history:
            p = item.get("pillar")
            v = item.get("views")
            if p in eligible and isinstance(v, (int, float)) and v > 0:
                scores.setdefault(str(p), []).append(float(v))
        if scores:
            best = max(scores.items(), key=lambda kv: sum(kv[1]) / len(kv[1]))[0]
            logger.info("Rotated analytics selected eligible recap pillar: %s (blocked=%s)", best, sorted(blocked))
            return best

    non_recent = [p for p in eligible if p not in recent_pillars]
    chosen = random.choice(non_recent or eligible)
    logger.info("Rotated recap pillar selected: %s (blocked=%s)", chosen, sorted(blocked))
    return chosen


def choose_pillar_80_20(history: list[dict[str, Any]] | None = None, preferred_pillar: str | None = None) -> str:
    """Backwards-compatible alias delegating to the anti-lock-in pillar rotator."""
    return choose_pillar_rotated(history=history, preferred_pillar=preferred_pillar)


def generate_recap_story(
    used_topics: list[str],
    preferred_pillar: str | None = None,
    history: list[dict[str, Any]] | None = None,
    cast_archetype: dict[str, str] | None = None,
    ceo_directives: dict[str, Any] | None = None,
    banned_stories: list[str] | None = None,
    exclude_pillars: set[str] | None = None,
) -> dict[str, Any]:
    pillar = choose_pillar_rotated(history=history, preferred_pillar=preferred_pillar, exclude_pillars=exclude_pillars)
    recent = ", ".join(used_topics[-25:]) if used_topics else "none yet"
    ceo = ceo_directives or {}

    extra_blocks: list[str] = [
        f"HARD COOLDOWN — STRICTLY FORBIDDEN TITLES/TROPES: {', '.join(HARD_COOLDOWN_TERMS)}.",
    ]
    if cast_archetype:
        extra_blocks.append(f"MANDATORY LEAD CASTING: {cast_archetype['lead_brief']}")
        extra_blocks.append(f"MANDATORY SIDE CASTING: {cast_archetype['side_brief']}")
    if banned_stories:
        extra_blocks.append(f"REJECTED DRAFTS FROM THIS RUN (pick a COMPLETELY different plot): {'; '.join(banned_stories)}")
    if ceo.get("banned_topics"):
        extra_blocks.append(f"CEO BANNED TOPICS: {', '.join(str(x) for x in ceo['banned_topics'][:10])}")
    if ceo.get("avoid_lessons"):
        extra_blocks.append(f"CEO AVOID LESSONS: {', '.join(str(x) for x in ceo['avoid_lessons'][:6])}")
    if ceo.get("winner_hooks"):
        extra_blocks.append(f"CEO HIGH-RETENTION HOOK PATTERNS: {', '.join(str(x) for x in ceo['winner_hooks'][:4])}")
    if ceo.get("radar_hint"):
        extra_blocks.append(f"CEO OPPORTUNITY RADAR HINT: {ceo['radar_hint']}")

    user_prompt = (
        f"Pillar: {pillar} — {RECAP_PILLARS[pillar]}\n"
        f"Already used topics (DO NOT repeat): {recent}\n"
        + "\n".join(extra_blocks)
        + "\nApply Four S's Hook -> Lock-In Zone -> Body Block 1 -> 20s Concrete Reversal -> Body Block 2 -> Twist + Direct CTA."
    )
    data = call_llm_json(SYSTEM_PROMPT, user_prompt, temperature=0.82, max_tokens=2800, tag="recap_script")
    scenes = data.get("scenes") or []
    if len(scenes) < 6:
        raise ValueError(f"Expected 6 recap scenes, got {len(scenes)}")
    data["scenes"] = scenes[:6]
    data["pillar"] = pillar
    data["title"] = sanitize_title(str(data.get("title", "")))
    logger.info("Generated v3 anti-slop FlickMind recap [%s]: %s", pillar, data["title"])
    return data
