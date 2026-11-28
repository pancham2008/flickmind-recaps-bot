"""Easy-to-Understand Telegram Alerts + Advanced Channel Growth Tracker (works for both @PanchamDocs & @DoggoLogic)."""

from __future__ import annotations

import json
import os
import urllib.request
from pathlib import Path
from typing import Any

from src.utils import get_logger, redact_secrets, safe_read_json

logger = get_logger("telegram")


def _post_telegram(text: str) -> bool:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        logger.info("Telegram skipped (TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID not configured).")
        return False

    payload = json.dumps(
        {"chat_id": chat_id, "text": redact_secrets(text)[:4000], "disable_web_page_preview": False}
    ).encode("utf-8")
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            if resp.status == 200:
                logger.info("Telegram message sent.")
                return True
    except Exception as exc:
        logger.warning("Telegram notification failed (non-blocking): %s", exc)
    return False


def send_unlisted_preview_alert(title: str, url: str, wait_minutes: int = 12) -> None:
    """Instant, crystal-clear alert when a Short enters UNLISTED before auto-publishing."""
    text = (
        f"🟡 Short UNLISTED Upload Zala! (Preview Ready)\n\n"
        f"📌 Title: {title}\n"
        f"⏳ {wait_minutes} minute YouTube HD check nantar aapoap PUBLIC hoil.\n"
        f"🔗 Preview Bagha: {url}"
    )
    _post_telegram(text)


def send_scheduled_upload_alert(title: str, url: str, timing_reason: str) -> None:
    """Instant, crystal-clear alert when a Short is uploaded & scheduled via Smart Auto-Timing."""
    text = (
        f"⏰ Navin Short Upload & Schedule Zala!\n\n"
        f"📌 Title: {title}\n"
        f"🕒 Public Timing: {timing_reason}\n"
        f"🔗 Link: {url}"
    )
    _post_telegram(text)


def _compute_advanced_tracker_lines(totals: dict[str, Any]) -> str:
    """Build rich growth tracker block directly from totals + local video_history.json."""
    total_vids = max(1, int(totals.get("total_videos", 0) or 0))
    total_views = int(totals.get("total_views", 0) or 0)
    total_likes = int(totals.get("total_likes", 0) or 0)
    total_comments = int(totals.get("total_comments", 0) or 0)

    avg_views = round(total_views / total_vids, 1)
    eng_rate = round(((total_likes + total_comments) / max(1, total_views)) * 100.0, 1)

    top_vid_line = ""
    try:
        root = Path(__file__).resolve().parent.parent
        hist = safe_read_json(root / "video_history.json", [])
        if isinstance(hist, list) and hist:
            scored = [v for v in hist if v.get("views") is not None]
            if scored:
                best = max(scored, key=lambda x: int(x.get("views") or 0))
                b_title = str(best.get("title", ""))[:48]
                top_vid_line = f"\n🏆 Top Video: {b_title} ({best.get('views', 0)} views)"
    except Exception:
        pass

    return (
        f"📊 ADVANCED CHANNEL TRACKER\n"
        f"• Total Shorts: {totals.get('total_videos', 0)} | Total Views: {total_views}\n"
        f"• Avg Views/Short: {avg_views} | Engagement: {eng_rate}%\n"
        f"• Likes: {total_likes} | Comments: {total_comments}"
        f"{top_vid_line}"
    )


def send_telegram_report(
    title: str,
    topic: str,
    url: str,
    hook_style: str,
    is_part2: bool,
    best_hook: str,
    totals: dict[str, Any],
    privacy_status: str = "public",
) -> None:
    st_low = str(privacy_status or "public").lower()
    if "scheduled" in st_low or "smart_scheduled" in st_low:
        status_pretty = f"⏰ Scheduled (Aapoap Public hoil) — {privacy_status}"
    elif "unlisted" in st_low:
        status_pretty = "🟡 UNLISTED (Processing check pending)"
    else:
        status_pretty = "🟢 LIVE PUBLIC (YouTube var live zala!)"

    mode_line = "🔥 Mode: Viral Part-2 Sequel" if is_part2 else "🎬 Mode: Fresh Daily Short"
    tracker_block = _compute_advanced_tracker_lines(totals)

    text = (
        f"✅ DAILY SHORT READY!\n\n"
        f"📌 Title: {title}\n"
        f"🎯 Topic: {topic}\n"
        f"{mode_line}\n"
        f"📢 Status: {status_pretty}\n"
        f"🔗 Link: {url}\n\n"
        f"🔥 Best Niche/Hook: {best_hook}\n\n"
        f"{tracker_block}"
    )
    _post_telegram(text)


def send_failure_alert(stage: str, error_message: str) -> None:
    text = (
        f"⚠️ ALERT: Automation run fail zala!\n"
        f"📍 Stage: {stage}\n"
        f"❌ Error: {redact_secrets(error_message)[:500]}"
    )
    _post_telegram(text)
