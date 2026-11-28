"""FlickMind (@FlickMindRecaps) — Autonomous Face-Locked Cinematic Story Recap Shorts Factory."""

from __future__ import annotations

import argparse
import json
import os
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.generate_art import generate_face_locked_scenes
from src.generate_script import generate_recap_story
from src.generate_voice import generate_recap_voiceover
from src.notify_telegram import _post_telegram, send_failure_alert
from src.render_video import render_recap_video
from src.reply_comments import auto_reply_recent_comments
from src.upload_youtube import upload_short
from src.utils import atomic_write_json, get_logger, safe_read_json

logger = get_logger("main")
REPO_ROOT = Path(__file__).resolve().parent


def build_zero_gap_scenes(img_paths: list[str], timings: list[dict[str, float]], total_duration: float) -> list[dict[str, Any]]:
    payload: list[dict[str, Any]] = []
    for idx, img in enumerate(img_paths):
        t_seg = timings[idx + 1] if (idx + 1) < len(timings) else {"start": idx * 6.0, "end": (idx + 1) * 6.0}
        payload.append({"img": img, "start": float(t_seg["start"]), "end": float(t_seg["end"])})
    if payload:
        payload[0]["start"] = 0.0
        for i in range(len(payload) - 1):
            payload[i]["end"] = payload[i + 1]["start"]
        payload[-1]["end"] = float(total_duration)
    return payload


def build_highlighted_caption_chunks(segments: list[str], timings: list[dict[str, float]], words_per_chunk: int = 3) -> list[dict[str, Any]]:
    chunks: list[dict[str, Any]] = []
    last_idx = len(segments) - 1
    for i, text in enumerate(segments):
        if i >= len(timings):
            break
        words = [w for w in str(text or "").split() if w]
        if not words:
            continue
        seg_start = float(timings[i]["start"])
        seg_dur = max(0.5, float(timings[i]["duration"]))
        groups = [words[k : k + words_per_chunk] for k in range(0, len(words), words_per_chunk)]
        total_chars = max(1, sum(len(" ".join(g)) for g in groups))
        cursor = seg_start
        for g_idx, g in enumerate(groups):
            txt = " ".join(g)
            # Highlight the longest/most impactful word in each 3-word chunk in crimson red!
            hi = max(range(len(g)), key=lambda wi: len(g[wi]))
            share = seg_dur * (len(txt) / total_chars)
            end_t = seg_start + seg_dur if g_idx == len(groups) - 1 else cursor + share
            chunks.append({"text": txt, "highlightIndex": hi, "start": round(cursor, 2), "end": round(end_t, 2), "isTwist": i == last_idx})
            cursor = end_t
    return chunks


def run_pipeline(dry_run: bool = False) -> None:
    cfg = json.loads((REPO_ROOT / "config.json").read_text(encoding="utf-8"))
    used_topics = safe_read_json(REPO_ROOT / "used_topics.json", default=[])
    if not isinstance(used_topics, list):
        used_topics = []
    history = safe_read_json(REPO_ROOT / "video_history.json", default=[])
    if not isinstance(history, list):
        history = []

    stage = "comments"
    try:
        if not dry_run and history:
            try:
                auto_reply_recent_comments(history, REPO_ROOT / "replied_comments.json", max_replies_per_run=6, enabled=True)
            except Exception as c_exc:
                logger.warning("Comment auto-reply skipped: %s", c_exc)

        stage = "script"
        story = generate_recap_story(used_topics)
        scenes = story["scenes"]

        stage = "voiceover"
        segments = [story["hook"]] + [s["narration"] for s in scenes] + [story["final_twist"]]
        audio_out = REPO_ROOT / "output" / "narration.mp3"
        voice_meta = generate_recap_voiceover(segments=segments, mp3_path=audio_out)

        stage = "face_locked_art"
        art_dir = REPO_ROOT / "remotion" / "public" / "art"
        img_paths = generate_face_locked_scenes(
            hero_desc=story["hero_character"],
            side_desc=story["side_character"],
            setting_bible=story["setting_bible"],
            scenes=scenes,
            art_dir=art_dir,
        )

        timings = voice_meta["timings"]
        scenes_payload = build_zero_gap_scenes(img_paths, timings, voice_meta["durationSec"])
        captions_payload = build_highlighted_caption_chunks(segments, timings, words_per_chunk=3)

        stage = "render"
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        output_mp4 = REPO_ROOT / "output" / f"recap_short_{stamp}.mp4"
        render_recap_video(
            audio_path=audio_out,
            duration_sec=voice_meta["durationSec"],
            twist_start_sec=voice_meta["twistStartSec"],
            scenes_payload=scenes_payload,
            captions_payload=captions_payload,
            brand_tag=cfg.get("channel_name", "FlickMind"),
            output_mp4=output_mp4,
            bgm_volume=float(cfg.get("bgm_volume", 0.16)),
        )

        if dry_run:
            logger.info("DRY RUN complete: %s", output_mp4)
            _post_telegram(
                f"🧪 FlickMind DRY-RUN Ready!\n"
                f"Title: {story['title']}\n"
                f"Duration: {voice_meta['durationSec']}s\n"
                f"Check GitHub Artifacts -> recap-short-preview"
            )
            return

        stage = "upload"
        wait_min = int(os.environ.get("UNLISTED_WAIT_MINUTES", str(cfg.get("unlisted_wait_minutes", 10))))
        slug = story.get("topic_slug") or story["title"]
        res = upload_short(
            video_path=output_mp4,
            title=story["title"],
            description=story["description"],
            tags=story.get("tags", ["movie recap", "story recap", "thriller shorts", "plot twist"]),
            privacy_status="public",
            category_id=str(cfg.get("category_id", "24")),
            made_for_kids=False,
            unlisted_wait_minutes=wait_min,
            schedule_ist_hour=None,
            history=history,
            topic=slug,
            contains_synthetic_media=bool(cfg.get("contains_synthetic_media", True)),
        )
        video_id = res.get("video_id", "")
        video_url = res.get("url") or (f"https://www.youtube.com/shorts/{video_id}" if video_id else "")

        used_topics.append(slug)
        history.append({"video_id": video_id, "title": story["title"], "pillar": story.get("pillar"), "topic": slug, "published_at": datetime.now(timezone.utc).isoformat()})
        atomic_write_json(REPO_ROOT / "used_topics.json", used_topics[-200:], create_backup=False)
        atomic_write_json(REPO_ROOT / "video_history.json", history[-200:], create_backup=False)

        _post_telegram(f"🎬 FlickMind Recap LIVE!\nTitle: {story['title']}\nLink: {video_url}")
    except Exception as exc:
        logger.error("Pipeline failed at '%s': %s", stage, exc)
        logger.debug(traceback.format_exc())
        send_failure_alert(stage, str(exc))
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    run_pipeline(dry_run=args.dry_run)
