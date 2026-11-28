"""Generate @MovieAnalyst-style 42-48s Thriller/Drama Story Recaps with locked Main + Side Character Bible."""

from __future__ import annotations

import random
from typing import Any

from src.llm_router import call_llm_json
from src.utils import get_logger

logger = get_logger("recap_script")

RECAP_PILLARS: dict[str, str] = {
    "delivery_mystery": "A night-shift delivery driver or courier notices a bizarre clue on a receipt or package that uncovers a gripping thriller twist.",
    "locked_room_thriller": "Two strangers trapped in an elevator, vault, or snowed-in cabin realize one of them is hiding a shocking secret.",
    "hidden_identity_drama": "An underestimated waiter, janitor, or quiet passenger turns out to be the exact person the arrogant villain fears most.",
    "clever_revenge_twist": "A calm, brilliant protagonist outsmarts a greedy boss, landlord, or scammer using one tiny unnoticed detail.",
    "survival_mindgame": "A high-stakes 60-second psychological test or interview where only one clever observation saves the hero.",
}

SYSTEM_PROMPT = """You are an elite viral Movie-Recap YouTube Shorts writer (like @MovieAnalyst) for @FlickMindRecaps (USA/Global audience).
Write a fast-paced, gripping, 100% ORIGINAL 42-48 second mini-movie thriller/drama recap with an unforgettable plot twist.

CRITICAL CHARACTER CONSISTENCY RULES:
- Define EXACTLY 2 concrete adult characters:
  1. "hero_character": Ultra-specific visual description of the main character (age 24-38, exact hair, exact face features, exact outfit — e.g. "26-year-old East Asian man with messy black hair, sharp eyes, wearing a worn dark-green bomber jacket over a white tee").
  2. "side_character": Ultra-specific visual description of the antagonist/partner (age 30-55, exact hair, glasses/beard, exact outfit — e.g. "48-year-old stern man with slicked-back silver hair, gold-rimmed glasses, wearing a tailored charcoal suit").
  3. "setting_bible": Consistent movie location & lighting (e.g. "rainy neon-lit upscale restaurant interior at night, warm tungsten cinematic lighting, shallow depth of field").
- Strictly 100% advertiser-friendly (NO graphic gore, NO blood, NO children in danger, NO real copyrighted movies).
- Narration must feel like an addictive movie recap ("This guy thought he was just delivering noodles... until he saw the note!"), total 105-128 spoken words (~42-48 seconds).
- End "final_twist" with the shocking reveal + 1 super short question ("Would you have opened the door? Comment YES or NO and subscribe!").

Output STRICT JSON with these exact keys:
{
  "title": "Addictive movie-recap title under 56 chars + 1 emoji + #Shorts",
  "hero_character": "Exact consistent portrait description of the main character",
  "side_character": "Exact consistent portrait description of the side character",
  "setting_bible": "Exact consistent location, color grading, and cinematic lighting",
  "hook": "Instant scroll-stopping 2-second movie-recap hook (9-14 words)",
  "scenes": [
    {
      "narration": "Fast, punchy movie-recap sentence (14-19 words)",
      "has_side_character": true,
      "scene_action": "Exact camera shot, character emotion, and action using the hero (and side character if true) inside the setting"
    }
  ],
  "final_twist": "Shocking plot twist reveal + short yes/no comment question and subscribe CTA (15-22 words)",
  "description": "2-sentence gripping recap description + 5 hashtags",
  "tags": ["movie recap", "story recap", "thriller shorts", "plot twist", "cinema", "shorts"],
  "topic_slug": "short-unique-kebab-slug"
}

Provide EXACTLY 6 scenes in "scenes".
"""


def generate_recap_story(used_topics: list[str], preferred_pillar: str | None = None) -> dict[str, Any]:
    pillar = preferred_pillar if preferred_pillar in RECAP_PILLARS else random.choice(list(RECAP_PILLARS.keys()))
    recent = ", ".join(used_topics[-25:]) if used_topics else "none yet"
    user_prompt = (
        f"Pillar: {pillar} — {RECAP_PILLARS[pillar]}\n"
        f"Already used topics (DO NOT repeat): {recent}\n"
        "Create a gripping 45-second movie-recap style thriller Short with 2 visually distinct locked characters, 6 cinematic scenes, and a jaw-dropping ending twist."
    )
    data = call_llm_json(SYSTEM_PROMPT, user_prompt, temperature=0.82, max_tokens=2600, tag="recap_script")
    scenes = data.get("scenes") or []
    if len(scenes) < 6:
        raise ValueError(f"Expected 6 recap scenes, got {len(scenes)}")
    data["scenes"] = scenes[:6]
    data["pillar"] = pillar
    if "#Shorts" not in str(data.get("title", "")):
        data["title"] = f"{str(data.get('title', 'He Noticed One Detail')).strip()[:85]} #Shorts"
    logger.info("Generated FlickMind recap [%s]: %s", pillar, data["title"])
    return data
