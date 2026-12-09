"""Anti-AI-Slop Engine for @FlickMindRecaps: rotating cast archetypes, cinema color styles, voices, and Gemini Vision QA."""

from __future__ import annotations

import base64
import json
import os
import random
import urllib.request
from pathlib import Path
from typing import Any

from src.utils import get_logger

logger = get_logger("recap_antislop")

# 6 distinct lead character archetypes so thumbnails NEVER reuse the same generic dark-haired man's face
CAST_ARCHETYPES: list[dict[str, str]] = [
    {
        "id": "east_asian_architect_f",
        "lead_brief": "29-year-old East Asian woman with a sleek black bob haircut, wearing a tailored camel trench coat over a cream turtleneck, sharp observant expression",
        "side_brief": "48-year-old silver-haired European hotel manager in a charcoal three-piece suit and round tortoiseshell glasses",
    },
    {
        "id": "silver_fox_auditor_m",
        "lead_brief": "52-year-old silver-haired man with neat wire-rimmed glasses and a weathered tweed blazer, calm analytical gaze",
        "side_brief": "34-year-old confident brunette woman executive in an emerald silk blouse and tailored black jacket",
    },
    {
        "id": "black_journalist_f",
        "lead_brief": "27-year-old Black woman with shoulder-length box braids, wearing an olive utility jacket and gold hoop earrings, focused expression",
        "side_brief": "41-year-old balding security chief with a thick mustache wearing a crisp white dress shirt and loosened tie",
    },
    {
        "id": "red_haired_paramedic_m",
        "lead_brief": "33-year-old red-haired man with light freckles wearing a dark burgundy wool sweater and silver wristwatch, composed look",
        "side_brief": "55-year-old aristocratic woman with white hair pinned in a chignon, pearl necklace, and navy cashmere coat",
    },
    {
        "id": "south_asian_surgeon_f",
        "lead_brief": "35-year-old South Asian woman with dark wavy hair tied in a low ponytail, wearing a crisp slate-gray blazer, poised expression",
        "side_brief": "39-year-old bearded auction house director wearing a tan corduroy jacket and vintage rectangular glasses",
    },
    {
        "id": "latino_mechanic_m",
        "lead_brief": "45-year-old Latino man with a short salt-and-pepper beard wearing a worn indigo denim work jacket, perceptive eyes",
        "side_brief": "31-year-old blonde corporate lawyer in a structured ivory blazer holding a leather briefcase",
    },
]

# 4 rotating cinema color/lighting treatments so videos don't share one flat teal-and-dark look
RECAP_VISUAL_STYLES: list[dict[str, str]] = [
    {
        "id": "warm_amber_noir",
        "label": "Warm Amber 35mm",
        "prompt_suffix": (
            "cinematic 35mm Kodak Vision3 500T film still, warm amber tungsten practical lighting, "
            "deep mahogany shadows, natural skin texture, shallow depth of field, vertical 9:16 composition, "
            "strictly no text, no subtitles, no watermark"
        ),
    },
    {
        "id": "overcast_scandi_daylight",
        "label": "Overcast Daylight Thriller",
        "prompt_suffix": (
            "European prestige thriller film still, crisp overcast natural window daylight, muted slate and warm stone palette, "
            "authentic natural facial expressions, realistic camera lens depth, vertical 9:16 composition, "
            "strictly no text, no subtitles, no watermark"
        ),
    },
    {
        "id": "golden_hour_anamorphic",
        "label": "Golden Hour Anamorphic",
        "prompt_suffix": (
            "late-afternoon golden hour anamorphic cinema still, warm directional sunlight and soft atmospheric haze, "
            "rich natural colors, subtle film grain, sharp focus on character eyes, vertical 9:16 composition, "
            "strictly no text, no subtitles, no watermark"
        ),
    },
    {
        "id": "high_contrast_neo_noir",
        "label": "Neo-Noir Contrast",
        "prompt_suffix": (
            "sleek high-contrast neo-noir movie still, dramatic side-key studio lighting with subtle crimson and warm ivory accents, "
            "crisp shadows, 50mm cinema lens bokeh, vertical 9:16 composition, "
            "strictly no text, no subtitles, no watermark"
        ),
    },
]

# 3 rotating narrator voices
RECAP_VOICE_PROFILES: list[dict[str, str]] = [
    {"id": "steffan_thriller", "voice": "en-US-SteffanNeural", "rate": "+3%", "pitch": "+0Hz"},
    {"id": "guy_noir", "voice": "en-US-GuyNeural", "rate": "+2%", "pitch": "-1Hz"},
    {"id": "eric_crisp", "voice": "en-US-EricNeural", "rate": "+2%", "pitch": "+1Hz"},
]


def choose_cast_archetype(history: list[dict[str, Any]] | None = None) -> dict[str, str]:
    """Rotate protagonist & side-character cast so the same face never repeats across uploads."""
    recent_ids = {
        str(h.get("cast_archetype") or "").strip()
        for h in (history or [])[-3:]
        if isinstance(h, dict) and h.get("cast_archetype")
    }
    candidates = [c for c in CAST_ARCHETYPES if c["id"] not in recent_ids]
    chosen = random.choice(candidates or CAST_ARCHETYPES)
    logger.info("Selected anti-slop cast archetype: %s", chosen["id"])
    return chosen


def choose_visual_style(history: list[dict[str, Any]] | None = None) -> dict[str, str]:
    """Rotate cinema lighting/color grading style, avoiding the last 2 styles used."""
    recent_ids = {
        str(h.get("visual_style") or "").strip()
        for h in (history or [])[-2:]
        if isinstance(h, dict) and h.get("visual_style")
    }
    candidates = [s for s in RECAP_VISUAL_STYLES if s["id"] not in recent_ids]
    chosen = random.choice(candidates or RECAP_VISUAL_STYLES)
    logger.info("Selected anti-slop cinema style: %s", chosen["id"])
    return chosen


def choose_voice_profile(history: list[dict[str, Any]] | None = None) -> dict[str, str]:
    """Rotate narrator voice profile, never repeating the immediately previous voice."""
    last_id = ""
    if history:
        for item in reversed(history):
            if isinstance(item, dict) and item.get("voice_profile"):
                last_id = str(item["voice_profile"]).strip()
                break
    candidates = [v for v in RECAP_VOICE_PROFILES if v["id"] != last_id]
    chosen = random.choice(candidates or RECAP_VOICE_PROFILES)
    logger.info("Selected anti-slop voice profile: %s (%s)", chosen["id"], chosen["voice"])
    return chosen


def inspect_frames_with_gemini_vision(
    frame_paths: list[Path],
    title: str,
    style_id: str,
    max_frames: int = 2,
) -> dict[str, Any]:
    """Pre-upload Gemini Vision QA check for face glitches, garbled text, or repetitive AI slop."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key or api_key.startswith("gsk_"):
        return {"status": "skipped", "reason": "no_valid_gemini_key", "slop_risk": "unknown"}

    valid_files = [p for p in frame_paths if p.exists() and p.is_file()][:max_frames]
    if not valid_files:
        return {"status": "skipped", "reason": "no_frames", "slop_risk": "unknown"}

    parts: list[dict[str, Any]] = [
        {
            "text": (
                f"You are a YouTube Shorts visual quality auditor for a thriller movie-recap channel. "
                f"Title: '{title}'. Target visual style: '{style_id}'. "
                "Inspect these generated frames for deformed faces/hands, garbled text, or generic AI slop, and return STRICT JSON: "
                '{"slop_risk": "low|medium|high", "has_garbled_text": true/false, "notes": "short 1-sentence verdict"}.'
            )
        }
    ]
    for fp in valid_files:
        b64 = base64.b64encode(fp.read_bytes()).decode("ascii")
        mime = "image/png" if fp.suffix.lower() == ".png" else "image/jpeg"
        parts.append({"inline_data": {"mime_type": mime, "data": b64}})

    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
    payload = {
        "contents": [{"parts": parts}],
        "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
    }
    try:
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=25) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
        text = (
            (((raw.get("candidates") or [{}])[0].get("content") or {}).get("parts") or [{}])[0].get("text") or "{}"
        )
        parsed = json.loads(text)
        result = {
            "status": "checked",
            "slop_risk": str(parsed.get("slop_risk") or "low").lower(),
            "has_garbled_text": bool(parsed.get("has_garbled_text", False)),
            "notes": str(parsed.get("notes") or "").strip()[:180],
        }
        logger.info("Gemini Vision QA: risk=%s garbled=%s — %s", result["slop_risk"], result["has_garbled_text"], result["notes"])
        return result
    except Exception as exc:
        logger.warning("Gemini Vision QA skipped gracefully: %s", exc)
        return {"status": "skipped", "reason": str(exc)[:120], "slop_risk": "unknown"}
