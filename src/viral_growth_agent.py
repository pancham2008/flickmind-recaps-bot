"""Universal Viral Retention, Comment-Trigger & Subscribe Agent for ALL Pancham YouTube Shorts Channels."""

from __future__ import annotations

from typing import Any

from src.llm_router import call_llm_json
from src.utils import get_logger

logger = get_logger("viral_growth_agent")

NICHE_PROFILES: dict[str, dict[str, str]] = {
    "documentary": {
        "tone": "dramatic, investigative, mind-blowing true history",
        "fallback_comment": "Could you have pulled this off? Comment YES or NO!",
        "fallback_subscribe": "Subscribe for tomorrow's untold true story.",
        "fallback_pin": "Be honest — would you have survived this? YES or NO 👇",
    },
    "comedy": {
        "tone": "playful, sarcastic, chaotic best-friend meme banter",
        "fallback_comment": "Tag the friend who ALWAYS does this 😂",
        "fallback_subscribe": "Subscribe or your pillow stays warm tonight.",
        "fallback_pin": "Which side are you on — Dog 1 or Dog 2? Comment below 😂👇",
    },
    "horror": {
        "tone": "chilling, quiet dread, psychological thriller",
        "fallback_comment": "Would you have opened that door? Comment YES or NO.",
        "fallback_subscribe": "Subscribe before 3 AM... if you dare.",
        "fallback_pin": "Did you catch the hidden clue in the first 3 seconds? 👀",
    },
    "science": {
        "tone": "fast, curious, mind-blowing 3D science explainer",
        "fallback_comment": "Would you try this for $10 million? Comment YES or NO!",
        "fallback_subscribe": "Subscribe for tomorrow's 3D science breakdown.",
        "fallback_pin": "What should we test in 3D next? Drop your idea below 👇",
    },
    "recap": {
        "tone": "gripping, fast-paced cinema thriller plot-twist narrator",
        "fallback_comment": "Did you see that twist coming? Comment YES or NO!",
        "fallback_subscribe": "Subscribe so you don't miss tomorrow's plot twist.",
        "fallback_pin": "Rate this plot twist from 1 to 10 in the comments 🎬👇",
    },
    "animal_stories": {
        "tone": "heartwarming, emotional, inspiring animal rescue story",
        "fallback_comment": "Would you adopt this brave little hero? Comment YES ❤️",
        "fallback_subscribe": "Subscribe for one heartwarming animal story every day.",
        "fallback_pin": "Drop a ❤️ if this loyal animal made your day!",
    },
}

SYSTEM_PROMPT = """You are an elite YouTube Shorts Retention & Viral Growth Director.
Your job is to analyze a draft YouTube Short's idea, hook, and script, and engineer:
1. A sharper 2-second scroll-stopping opening hook (only if the original hook can be stronger).
2. A crisp 5-8 word mid-video curiosity bridge that keeps viewers watching until the end.
3. A super short, effortless, topic-specific comment question (YES/NO, 1-word, or 1-to-10 rating — NEVER a long essay question) that makes viewers feel compelled to comment.
4. A natural, non-begging Subscribe line that matches the channel's exact tone (NEVER say "please like share and subscribe guys").
5. A ready-to-pin first comment that sparks debate.

Output STRICT JSON with these exact keys:
{
  "viral_score": 88,
  "upgraded_hook": "Sharp 8-13 word opening hook",
  "mid_retention_bridge": "Short 5-8 word curiosity line before the climax",
  "comment_question": "Ultra-short topic-specific question (6-11 words, easy 1-word/yes-no answer)",
  "subscribe_line": "Punchy 5-10 word tone-matched subscribe trigger",
  "combined_outro": "1 smooth spoken closing sentence combining comment_question + subscribe_line (12-18 words max)",
  "pinned_comment": "Engaging 1-line pinned comment with 1 emoji",
  "diagnosis": "1 short sentence explaining what makes this Short hook & convert"
}
"""


def _fallback_result(niche: str, hook: str) -> dict[str, Any]:
    prof = NICHE_PROFILES.get(niche, NICHE_PROFILES["science"])
    cq = prof["fallback_comment"]
    sl = prof["fallback_subscribe"]
    return {
        "viral_score": 80,
        "upgraded_hook": hook,
        "mid_retention_bridge": "Wait until you see what happens next.",
        "comment_question": cq,
        "subscribe_line": sl,
        "combined_outro": f"{cq} {sl}",
        "pinned_comment": prof["fallback_pin"],
        "diagnosis": "Applied verified niche fallback growth triggers.",
    }


def optimize_viral_triggers(
    niche: str,
    title: str,
    hook: str,
    script_summary: str,
    ending_line: str = "",
) -> dict[str, Any]:
    """Analyze any channel's Short script and return upgraded hook, comment bait, subscribe CTA & pinned comment."""
    key = niche.strip().lower()
    prof = NICHE_PROFILES.get(key, NICHE_PROFILES["science"])
    user_prompt = (
        f"Channel Niche: {key} (Tone: {prof['tone']})\n"
        f"Title: {title}\n"
        f"Draft Hook: {hook}\n"
        f"Story Summary: {script_summary[:900]}\n"
        f"Draft Ending: {ending_line}\n\n"
        "Analyze this Short and craft the highest-retention hook, mid-video watch trigger, "
        "effortless topic-specific comment question, and natural subscribe line."
    )
    try:
        res = call_llm_json(SYSTEM_PROMPT, user_prompt, temperature=0.72, max_tokens=700, tag=f"growth_{key}")
        combined = str(res.get("combined_outro") or "").strip()
        if not combined:
            cq = str(res.get("comment_question") or prof["fallback_comment"]).strip()
            sl = str(res.get("subscribe_line") or prof["fallback_subscribe"]).strip()
            combined = f"{cq} {sl}"
        out = {
            "viral_score": int(res.get("viral_score", 85)),
            "upgraded_hook": str(res.get("upgraded_hook") or hook).strip(),
            "mid_retention_bridge": str(res.get("mid_retention_bridge") or "").strip(),
            "comment_question": str(res.get("comment_question") or prof["fallback_comment"]).strip(),
            "subscribe_line": str(res.get("subscribe_line") or prof["fallback_subscribe"]).strip(),
            "combined_outro": combined,
            "pinned_comment": str(res.get("pinned_comment") or prof["fallback_pin"]).strip(),
            "diagnosis": str(res.get("diagnosis") or "").strip(),
        }
        logger.info("Viral Growth Agent [%s] score=%d | outro='%s'", key, out["viral_score"], out["combined_outro"])
        return out
    except Exception as exc:
        logger.warning("Viral Growth Agent [%s] fallback used (%s)", key, exc)
        return _fallback_result(key, hook)
