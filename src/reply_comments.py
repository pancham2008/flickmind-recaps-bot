"""Moderated AI Comment Manager: spam filtering, high-risk safety guardrails, concise natural replies, atomic tracking."""

from __future__ import annotations

import json
import os
import re
import urllib.request
from pathlib import Path
from typing import Any

from src.utils import atomic_write_json, get_logger, redact_secrets, safe_read_json

logger = get_logger("comments")

SPAM_PATTERNS = [
    re.compile(r"https?://|www\.|t\.me/|wa\.me/|bit\.ly/|tinyurl\.", re.IGNORECASE),
    re.compile(r"\b(whatsapp|telegram|crypto|forex|binary\s+options|dm\s+me|invest\s+now|cashapp|free\s+gift)\b", re.IGNORECASE),
    re.compile(r"\b(check\s+my\s+channel|sub\s+for\s+sub|sub4sub|pinned\s+comment|contact\s+\+?\d{7,})\b", re.IGNORECASE),
]

HIGH_RISK_PATTERNS = [
    re.compile(r"\b(kill\s+yourself|suicide|self[\-\s]?harm|die\b|bomb|shoot|threat|lawsuit|sue\s+you|lawyer|defamation)\b", re.IGNORECASE),
    re.compile(r"\b(api\s*key|password|token|secret|credentials|address|phone\s+number|ssn)\b", re.IGNORECASE),
]


def classify_comment(text: str) -> str:
    """Classify a viewer comment as 'spam', 'high_risk', 'question', or 'normal'."""
    t = str(text or "").strip()
    if len(t) < 2:
        return "spam"
    for pat in HIGH_RISK_PATTERNS:
        if pat.search(t):
            return "high_risk"
    for pat in SPAM_PATTERNS:
        if pat.search(t):
            return "spam"
    if "?" in t or re.match(r"^(how|why|what|when|where|can|does|is|are|do)\b", t.lower()):
        return "question"
    return "normal"


def _load_replied(path: Path) -> set[str]:
    data = safe_read_json(path, {"replied_ids": []})
    return set(data.get("replied_ids", []))


def _save_replied(path: Path, ids: set[str]) -> None:
    atomic_write_json(path, {"replied_ids": sorted(ids)[-500:]})


def _draft_reply_via_groq(video_title: str, commenter: str, comment_text: str) -> str:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key.startswith("gsk_"):
        return "Appreciate you chiming in — glad this breakdown was helpful!"

    prompt = (
        f"You are the helpful creator of @PanchamDocs, a USA consumer money-psychology YouTube Shorts channel.\n"
        f"Video title: {video_title}\n"
        f"Viewer ({commenter}) commented: {comment_text}\n\n"
        f"Write a natural, concise reply (1-2 sentences, max 170 chars). "
        f"Answer genuine questions clearly without making unsupported legal/financial claims. "
        f"Never reveal private details or sound robotic. Return ONLY the reply text."
    )
    payload = json.dumps(
        {
            "model": "openai/gpt-oss-20b",
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.7,
            "max_tokens": 110,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        "https://api.groq.com/openai/v1/chat/completions",
        data=payload,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "daily-shorts-bot/2.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            txt = redact_secrets(body["choices"][0]["message"]["content"].strip().strip('"'))
            return txt[:220] if txt else "Thanks for sharing your take — stay sharp out there!"
    except Exception:
        return "Good catch! Thanks for watching and sharing your perspective."


def auto_reply_recent_comments(
    videos: list[dict[str, Any]],
    replied_path: Path,
    max_replies_per_run: int = 8,
    enabled: bool = True,
) -> list[str]:
    """Reply safely to genuine comments on recent Shorts while skipping spam and high-risk comments."""
    if not enabled or not videos:
        return []
    cid = os.environ.get("YOUTUBE_CLIENT_ID", "").strip()
    csec = os.environ.get("YOUTUBE_CLIENT_SECRET", "").strip()
    rtok = os.environ.get("YOUTUBE_REFRESH_TOKEN", "").strip()
    if not all([cid, csec, rtok]):
        return []

    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build

        creds = Credentials(
            token=None,
            refresh_token=rtok,
            token_uri="https://oauth2.googleapis.com/token",
            client_id=cid,
            client_secret=csec,
        )
        creds.refresh(Request())
        yt = build("youtube", "v3", credentials=creds)
    except Exception as exc:
        logger.warning("Comment auth skipped: %s", exc)
        return []

    replied_ids = _load_replied(replied_path)
    replies_sent = 0
    viewer_questions: list[str] = []
    sent_texts: set[str] = set()

    for v in videos[-6:]:
        vid = v.get("video_id", "")
        if not vid or replies_sent >= max_replies_per_run:
            break
        try:
            resp = yt.commentThreads().list(part="snippet", videoId=vid, maxResults=10, order="time").execute()
        except Exception as exc:
            logger.warning("Comment listing skipped (requires youtube.force-ssl scope): %s", exc)
            return viewer_questions

        for item in resp.get("items", []):
            if replies_sent >= max_replies_per_run:
                break
            top_id = item["id"]
            if top_id in replied_ids:
                continue
            sn = item["snippet"]["topLevelComment"]["snippet"]
            text = str(sn.get("textDisplay", "")).strip()
            author = str(sn.get("authorDisplayName", "Viewer"))

            label = classify_comment(text)
            if label in ("spam", "high_risk"):
                logger.info("Moderation safeguard skipped %s comment %s", label, top_id)
                replied_ids.add(top_id)
                continue

            if label == "question":
                viewer_questions.append(text[:140])

            reply_text = _draft_reply_via_groq(v.get("title", ""), author, text)
            if reply_text.lower() in sent_texts:
                reply_text = f"Thanks {author.lstrip('@')} — {reply_text}"

            try:
                yt.comments().insert(
                    part="snippet",
                    body={"snippet": {"parentId": top_id, "textOriginal": reply_text}},
                ).execute()
                replied_ids.add(top_id)
                sent_texts.add(reply_text.lower())
                replies_sent += 1
                logger.info("Replied to %s: %s...", author, reply_text[:60])
            except Exception as exc:
                logger.warning("Reply insert skipped: %s", exc)
                break

    _save_replied(replied_path, replied_ids)
    return viewer_questions
