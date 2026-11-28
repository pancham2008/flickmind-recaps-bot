"""Hardened YouTube Data API v3 Uploader + Smart Auto-Timing Agent (Auto-Shifts Publish Time on Low Views)."""

from __future__ import annotations

import os
import random
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from src.notify_telegram import send_scheduled_upload_alert, send_unlisted_preview_alert
from src.render_video import validate_rendered_video
from src.utils import get_logger, retry_with_backoff

logger = get_logger("youtube_upload")

IST = timezone(timedelta(hours=5, minutes=30))
MORNING_SLOTS_IST = [(6, 0), (7, 30), (9, 0)]
EVENING_SLOTS_IST = [(18, 0), (20, 0), (22, 0)]


def get_authenticated_service():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    client_id = os.environ.get("YOUTUBE_CLIENT_ID", "").strip()
    client_secret = os.environ.get("YOUTUBE_CLIENT_SECRET", "").strip()
    refresh_token = os.environ.get("YOUTUBE_REFRESH_TOKEN", "").strip()

    if not all([client_id, client_secret, refresh_token]):
        raise RuntimeError(
            "Missing YouTube OAuth secrets: YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET, YOUTUBE_REFRESH_TOKEN."
        )

    creds = Credentials(
        token=None,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret,
    )
    creds.refresh(Request())
    return build("youtube", "v3", credentials=creds)


def _slot_label(h: int, m: int) -> str:
    return f"{h:02d}:{m:02d}"


def choose_smart_publish_at_ist(
    history: list[dict[str, Any]] | None = None,
    now_utc: datetime | None = None,
) -> tuple[str | None, str]:
    """Smart Auto-Timing Agent:
    Detects low views on current posting time and automatically shifts YouTube native `publishAt`
    to the highest-performing or next untested IST slot (Morning: 6:00/7:30/9:00 AM | Evening: 6:00/8:00/10:00 PM).
    Returns (publish_at_utc_iso_or_None, reason_text).
    """
    now = (now_utc or datetime.now(timezone.utc)).astimezone(IST)

    # Only auto-schedule during the Morning (04:00-09:00 IST) or Evening (16:00-22:00 IST) autopilot windows
    if 4 <= now.hour < 9:
        candidates = MORNING_SLOTS_IST
    elif 16 <= now.hour < 22:
        candidates = EVENING_SLOTS_IST
    else:
        return None, "manual_window_unlisted_12m"

    # Keep only slots at least 15 minutes in the future
    valid_slots: list[tuple[int, int, datetime]] = []
    for h, m in candidates:
        target = now.replace(hour=h, minute=m, second=0, microsecond=0)
        diff_mins = (target - now).total_seconds() / 60.0
        if 15.0 <= diff_mins <= 300.0:
            valid_slots.append((h, m, target))

    if not valid_slots:
        return None, "no_future_slot_unlisted_12m"

    # Measure past average views per slot from video_history.json
    slot_views: dict[str, list[int]] = {_slot_label(h, m): [] for h, m, _ in valid_slots}
    all_live_views: list[int] = []
    for item in (history or []):
        v = item.get("views")
        if v is None:
            continue
        views_int = int(v)
        all_live_views.append(views_int)
        # Match by recorded publish_slot_ist OR uploaded_at IST hour
        rec_slot = str(item.get("publish_slot_ist", "")).strip()
        if rec_slot in slot_views:
            slot_views[rec_slot].append(views_int)
            continue
        ts = str(item.get("uploaded_at", ""))
        if ts:
            try:
                dt_ist = datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(IST)
                nearest = min(valid_slots, key=lambda s: abs((s[0] * 60 + s[1]) - (dt_ist.hour * 60 + dt_ist.minute)))
                if abs((nearest[0] * 60 + nearest[1]) - (dt_ist.hour * 60 + dt_ist.minute)) <= 45:
                    slot_views[_slot_label(nearest[0], nearest[1])].append(views_int)
            except Exception:
                pass

    channel_avg = (sum(all_live_views) / len(all_live_views)) if all_live_views else 0.0
    default_slot = valid_slots[0]
    default_lbl = _slot_label(default_slot[0], default_slot[1])
    def_stats = slot_views[default_lbl]

    chosen = default_slot
    reason = f"Default prime slot {default_lbl} IST (collecting baseline views)"

    # If default slot has >= 3 videos and underperforms (< 500 views or below channel avg), auto-shift!
    if len(def_stats) >= 3:
        def_avg = sum(def_stats) / len(def_stats)
        untested = [s for s in valid_slots if len(slot_views[_slot_label(s[0], s[1])]) < 3]
        if (def_avg < 500 or def_avg < channel_avg) and untested:
            chosen = untested[0]
            reason = f"Auto-shifted from {default_lbl} ({def_avg:.0f} avg views) -> testing {_slot_label(chosen[0], chosen[1])} IST"
        else:
            # All slots tested or strong performance: 80% exploit best slot, 20% explore
            scored = [
                (sum(slot_views[_slot_label(s[0], s[1])]) / max(1, len(slot_views[_slot_label(s[0], s[1])])), s)
                for s in valid_slots
            ]
            scored.sort(key=lambda x: x[0], reverse=True)
            if len(scored) > 1 and random.random() < 0.20:
                chosen = scored[1][1]
                reason = f"20% timing experiment -> {_slot_label(chosen[0], chosen[1])} IST"
            else:
                chosen = scored[0][1]
                reason = f"Winning peak slot {_slot_label(chosen[0], chosen[1])} IST ({scored[0][0]:.0f} avg views)"

    target_utc = chosen[2].astimezone(timezone.utc)
    return target_utc.strftime("%Y-%m-%dT%H:%M:%SZ"), reason


def compute_next_ist_publish_at(target_ist_hour: int = 6, target_ist_minute: int = 0) -> str | None:
    now_ist = datetime.now(timezone.utc).astimezone(IST)
    target_ist = now_ist.replace(hour=target_ist_hour, minute=target_ist_minute, second=0, microsecond=0)
    diff_mins = (target_ist - now_ist).total_seconds() / 60.0
    if 15.0 <= diff_mins <= 240.0:
        return target_ist.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return None


def check_duplicate_upload(history: list[dict[str, Any]], topic: str, title: str) -> bool:
    """Prevent accidental double-upload within 30 minutes while cleanly allowing 2 distinct daily Shorts."""
    now_utc = datetime.now(timezone.utc)
    t_low = topic.strip().lower()
    ti_low = title.strip().lower()
    for item in history[-10:]:
        ts = str(item.get("uploaded_at", ""))
        if not ts:
            continue
        try:
            dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            age_mins = abs((now_utc - dt).total_seconds()) / 60.0
            if age_mins <= 30.0 and (
                str(item.get("topic", "")).strip().lower() == t_low
                or str(item.get("title", "")).strip().lower() == ti_low
            ):
                return True
        except Exception:
            pass
    return False


def verify_video_processing(youtube: Any, video_id: str) -> tuple[bool, str]:
    try:
        resp = youtube.videos().list(part="status,processingDetails", id=video_id).execute()
        items = resp.get("items", [])
        if not items:
            return False, "video_not_found"
        st = items[0].get("status", {})
        proc = items[0].get("processingDetails", {})
        upload_status = str(st.get("uploadStatus", "unknown")).lower()
        proc_status = str(proc.get("processingStatus", "unknown")).lower()
        if upload_status in ("failed", "rejected", "deleted"):
            return False, f"upload_status={upload_status}"
        if proc_status in ("failed", "terminated"):
            return False, f"processing_status={proc_status}"
        return True, f"upload={upload_status}, processing={proc_status}"
    except Exception as exc:
        logger.warning("Processing status check warning (%s); proceeding cautiously.", exc)
        return True, "check_unavailable"


def upload_short(
    video_path: Path,
    title: str,
    description: str,
    tags: list[str],
    privacy_status: str = "public",
    category_id: str = "27",
    made_for_kids: bool = False,
    unlisted_wait_minutes: int = 12,
    schedule_ist_hour: int | None = 6,
    history: list[dict[str, Any]] | None = None,
    topic: str = "",
    contains_synthetic_media: bool | None = None,
) -> dict[str, Any]:
    from googleapiclient.http import MediaFileUpload

    validate_rendered_video(video_path)

    if history and check_duplicate_upload(history, topic, title):
        raise RuntimeError(f"Duplicate upload prevented: '{title}' was already uploaded today.")

    youtube = get_authenticated_service()
    target_privacy = str(privacy_status or "public").strip().lower()

    # Proven Shorts-feed seeding mode: always upload UNLISTED (12m HD check + instant Telegram preview) -> PUBLIC!
    # (Optional: set USE_PUBLISH_AT=true in env to re-enable private->publishAt scheduling later)
    publish_at_iso: str | None = None
    timing_reason = "unlisted_12m_to_public"
    if os.environ.get("USE_PUBLISH_AT", "false").strip().lower() == "true" and target_privacy == "public" and schedule_ist_hour is not None:
        publish_at_iso, timing_reason = choose_smart_publish_at_ist(history=history)

    use_delayed_publish = target_privacy == "public" and not publish_at_iso and unlisted_wait_minutes > 0
    initial_privacy = "private" if publish_at_iso else ("unlisted" if use_delayed_publish else target_privacy)

    if contains_synthetic_media is None:
        contains_synthetic_media = os.environ.get("CONTAINS_SYNTHETIC_MEDIA", "false").strip().lower() == "true"

    body = {
        "snippet": {
            "title": title[:100],
            "description": description[:5000],
            "tags": tags[:15],
            "categoryId": str(category_id),
            "defaultLanguage": "en",
            "defaultAudioLanguage": "en-US",
        },
        "status": {
            "privacyStatus": initial_privacy,
            "selfDeclaredMadeForKids": bool(made_for_kids),
            "containsSyntheticMedia": bool(contains_synthetic_media),
            "license": "youtube",
            "embeddable": True,
            **({"publishAt": publish_at_iso} if publish_at_iso else {}),
        },
    }

    def _do_upload() -> dict[str, Any]:
        media = MediaFileUpload(str(video_path), mimetype="video/mp4", resumable=True)
        request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
        resp = None
        while resp is None:
            _, resp = request.next_chunk()
        return resp

    response = retry_with_backoff(_do_upload, retries=2, base_delay=5.0, label="YouTube videos.insert")
    video_id = response.get("id", "")
    if not video_id:
        raise RuntimeError("YouTube upload returned no video ID.")
    short_url = f"https://www.youtube.com/shorts/{video_id}"
    final_privacy = initial_privacy
    processing_note = f"smart_scheduled ({timing_reason})" if publish_at_iso else "direct_upload"

    if publish_at_iso:
        logger.info("Smart Auto-Timing scheduled (%s): %s", timing_reason, short_url)
        send_scheduled_upload_alert(title=title, url=short_url, timing_reason=timing_reason)

    if use_delayed_publish:
        logger.info("Uploaded as UNLISTED first: %s", short_url)
        send_unlisted_preview_alert(title=title, url=short_url, wait_minutes=unlisted_wait_minutes)
        total_secs = int(unlisted_wait_minutes * 60)
        elapsed = 0
        while elapsed < total_secs:
            nap = min(120, total_secs - elapsed)
            time.sleep(nap)
            elapsed += nap

        youtube_pub = get_authenticated_service()
        is_ready, processing_note = verify_video_processing(youtube_pub, video_id)
        extra_polls = 0
        while is_ready and "processing=processing" in processing_note and extra_polls < 3:
            time.sleep(60)
            extra_polls += 1
            is_ready, processing_note = verify_video_processing(youtube_pub, video_id)
        if not is_ready:
            return {
                "video_id": video_id,
                "url": short_url,
                "privacy_status": "unlisted",
                "initial_privacy": "unlisted",
                "unlisted_wait_minutes": unlisted_wait_minutes,
                "processing_status": processing_note,
            }

        def _flip_public() -> None:
            youtube_pub.videos().update(
                part="status",
                body={"id": video_id, "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": bool(made_for_kids)}},
            ).execute()

        retry_with_backoff(_flip_public, retries=2, base_delay=3.0, label="YouTube videos.update(public)")
        final_privacy = "public"
        logger.info("Published to PUBLIC after %d min (%s): %s", unlisted_wait_minutes, processing_note, short_url)

    return {
        "video_id": video_id,
        "url": short_url,
        "privacy_status": final_privacy,
        "initial_privacy": initial_privacy,
        "unlisted_wait_minutes": unlisted_wait_minutes if use_delayed_publish else 0,
        "processing_status": processing_note,
    }
