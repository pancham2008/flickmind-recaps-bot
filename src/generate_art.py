"""Generate Face-Locked Cinematic Scenes via Cloudflare FLUX.2 [klein] 4B with rotating cinema styles & 3-account failover."""

from __future__ import annotations

import base64
import json
import os
import random
import re
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any

from src.utils import get_logger

logger = get_logger("recap_art")

CINEMA_STYLE = (
    "cinematic 35mm movie still, dramatic film color grading, shallow depth of field, "
    "natural facial expressions, crisp studio film lighting, vertical 9:16 composition, "
    "strictly no text, no subtitles, no watermark"
)

# Words that frequently trigger Cloudflare FLUX.2 HTTP 400 safety filters
_UNSAFE_REPLACEMENTS = [
    (r"\b(bloody|bloodstained|blood|gore|gory)\b", "crimson shadow"),
    (r"\b(corpse|dead body|cadaver|skull|skeleton)\b", "mysterious silhouette"),
    (r"\b(gun|pistol|rifle|shotgun|knife|blade|dagger|weapon|axe)\b", "flashlight"),
    (r"\b(murder|murderer|killer|assassin|slaughter|stab|shoot|strangle)\b", "mysterious suspect"),
    (r"\b(wound|wounded|bleeding|scarred|bruised|injured|beaten)\b", "weathered"),
    (r"\b(suicide|self-harm|hanging|noose|overdose|poison)\b", "tense mystery"),
    (r"\b(nude|naked|lingerie|underwear|sexy|erotic)\b", "dressed in a dark coat"),
    (r"\b(child|kid|minor|teenager|schoolgirl|schoolboy)\b", "young adult"),
]

SAFE_HERO_FALLBACK = (
    "Clean cinematic close-up portrait of a composed 32-year-old protagonist in a tailored trench coat, "
    "alert cinema expression, natural film lighting"
)
SAFE_SIDE_FALLBACK = (
    "Clean cinematic close-up portrait of a sharp 45-year-old investigator in a tweed blazer and glasses, "
    "serious movie expression, natural film lighting"
)


def _get_cf_accounts() -> list[tuple[str, str, str]]:
    accs: list[tuple[str, str, str]] = []
    if os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip() and os.environ.get("CLOUDFLARE_API_TOKEN", "").strip():
        accs.append(("CF#1", os.environ["CLOUDFLARE_ACCOUNT_ID"].strip(), os.environ["CLOUDFLARE_API_TOKEN"].strip()))
    if os.environ.get("CLOUDFLARE_ACCOUNT_ID_2", "").strip() and os.environ.get("CLOUDFLARE_API_TOKEN_2", "").strip():
        accs.append(("CF#2", os.environ["CLOUDFLARE_ACCOUNT_ID_2"].strip(), os.environ["CLOUDFLARE_API_TOKEN_2"].strip()))
    if os.environ.get("CLOUDFLARE_ACCOUNT_ID_3", "").strip() and os.environ.get("CLOUDFLARE_API_TOKEN_3", "").strip():
        accs.append(("CF#3", os.environ["CLOUDFLARE_ACCOUNT_ID_3"].strip(), os.environ["CLOUDFLARE_API_TOKEN_3"].strip()))
    return accs


def _clean_prompt(raw: str) -> str:
    txt = re.sub(r"[\r\n\t\"`]+", " ", str(raw or "")).strip()
    for pattern, repl in _UNSAFE_REPLACEMENTS:
        txt = re.sub(pattern, repl, txt, flags=re.IGNORECASE)
    return re.sub(r"\s{2,}", " ", txt)[:750]


def build_multipart_body(fields: dict[str, str], files: list[tuple[str, str, bytes, str]]) -> tuple[bytes, str]:
    """Pure stdlib multipart/form-data builder for Cloudflare FLUX.2 [klein] 4B reference-image inputs."""
    boundary = f"----FlickMindBoundary{uuid.uuid4().hex}"
    chunks: list[bytes] = []
    for k, v in fields.items():
        chunks.append(f"--{boundary}\r\n".encode("utf-8"))
        chunks.append(f'Content-Disposition: form-data; name="{k}"\r\n\r\n'.encode("utf-8"))
        chunks.append(str(v).encode("utf-8") + b"\r\n")
    for field_name, filename, data, ctype in files:
        chunks.append(f"--{boundary}\r\n".encode("utf-8"))
        chunks.append(f'Content-Disposition: form-data; name="{field_name}"; filename="{filename}"\r\n'.encode("utf-8"))
        chunks.append(f"Content-Type: {ctype}\r\n\r\n".encode("utf-8"))
        chunks.append(data + b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def _decode_cf_image(raw: bytes, content_type: str) -> bytes:
    if "image/" in content_type:
        return raw
    b64 = (json.loads(raw.decode("utf-8")).get("result") or {}).get("image")
    if not b64:
        raise RuntimeError("Cloudflare returned no image bytes")
    return base64.b64decode(b64)


def _call_flux2_klein(
    acc_id: str,
    tok: str,
    prompt: str,
    width: int = 768,
    height: int = 1344,
    seed: int | None = None,
    ref_images: list[tuple[str, bytes]] | None = None,
) -> bytes:
    url = f"https://api.cloudflare.com/client/v4/accounts/{acc_id}/ai/run/@cf/black-forest-labs/flux-2-klein-4b"
    fields = {"prompt": prompt[:1000], "width": str(width), "height": str(height)}
    if seed is not None:
        fields["seed"] = str(seed)
    files: list[tuple[str, str, bytes, str]] = []
    for i, (fname, data) in enumerate((ref_images or [])[:4]):
        files.append((f"input_image_{i}", fname, data, "image/jpeg"))
    body, content_type = build_multipart_body(fields, files)
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Authorization": f"Bearer {tok}", "Content-Type": content_type, "User-Agent": "flickmind-bot/3.0"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=75) as resp:
            return _decode_cf_image(resp.read(), resp.headers.get("Content-Type", ""))
    except urllib.error.HTTPError as err:
        detail = ""
        try:
            detail = err.read().decode("utf-8", errors="ignore")[:240]
        except Exception:
            pass
        logger.warning("FLUX.2-klein HTTP %s: %s", err.code, detail)
        raise


def _call_flux1_fallback(acc_id: str, tok: str, prompt: str) -> bytes:
    url = f"https://api.cloudflare.com/client/v4/accounts/{acc_id}/ai/run/@cf/black-forest-labs/flux-1-schnell"
    req = urllib.request.Request(
        url,
        data=json.dumps({"prompt": prompt[:1000], "steps": 5}).encode("utf-8"),
        headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json", "User-Agent": "flickmind-bot/3.0"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=65) as resp:
        return _decode_cf_image(resp.read(), resp.headers.get("Content-Type", ""))


def generate_face_locked_scenes(
    hero_desc: str,
    side_desc: str,
    setting_bible: str,
    scenes: list[dict[str, Any]],
    art_dir: Path,
    style_suffix: str | None = None,
) -> list[str]:
    """Generate locked Hero + Side Character references, then render all 6 scenes with 3-tier recovery & 3-account CF failover."""
    art_dir.mkdir(parents=True, exist_ok=True)
    accounts = _get_cf_accounts()
    if not accounts:
        raise RuntimeError("CLOUDFLARE_ACCOUNT_ID / CLOUDFLARE_API_TOKEN missing.")

    active_style = (style_suffix or "").strip() or CINEMA_STYLE
    story_seed = random.randint(1000, 99999)
    active = 0

    def _run_with_account_fallback(fn_call):
        nonlocal active
        retried_429_current = False
        while active < len(accounts):
            label, aid, tok = accounts[active]
            try:
                return label, fn_call(aid, tok)
            except urllib.error.HTTPError as err:
                if err.code == 429:
                    if not retried_429_current:
                        retried_429_current = True
                        logger.warning("[%s] Transient 429 — waiting 3s before retry...", label)
                        time.sleep(3.0)
                        continue
                    logger.warning("[%s] 429 quota hit — switching backup account...", label)
                    active += 1
                    retried_429_current = False
                else:
                    raise
        raise RuntimeError(f"All {len(accounts)} Cloudflare accounts exhausted (429).")

    def _generate_resilient(
        primary_prompt: str,
        safe_prompt: str,
        width: int,
        height: int,
        seed: int,
        ref_images: list[tuple[str, bytes]] | None = None,
        tag: str = "frame",
    ) -> tuple[str, bytes]:
        try:
            return _run_with_account_fallback(
                lambda aid, tok: _call_flux2_klein(aid, tok, primary_prompt, width=width, height=height, seed=seed, ref_images=ref_images)
            )
        except Exception as exc1:
            logger.warning("[%s] Tier-1 FLUX.2 failed (%s) — retrying Tier-2 safe FLUX.2 prompt...", tag, exc1)
            time.sleep(1.0)
        try:
            return _run_with_account_fallback(
                lambda aid, tok: _call_flux2_klein(aid, tok, safe_prompt, width=width, height=height, seed=seed + 100, ref_images=ref_images)
            )
        except Exception as exc2:
            logger.warning("[%s] Tier-2 FLUX.2 failed (%s) — falling back to Tier-3 FLUX.1-schnell...", tag, exc2)
            time.sleep(1.0)
        return _run_with_account_fallback(lambda aid, tok: _call_flux1_fallback(aid, tok, safe_prompt))

    # Step 1: Generate Hero Reference Portrait (input_image_0)
    hero_prompt = f"Clean cinematic close-up portrait of {_clean_prompt(hero_desc)}, neutral movie lighting, {active_style}"
    label, hero_bytes = _generate_resilient(
        primary_prompt=hero_prompt,
        safe_prompt=f"{SAFE_HERO_FALLBACK}, {active_style}",
        width=768,
        height=1024,
        seed=story_seed,
        ref_images=None,
        tag="hero_ref",
    )
    (art_dir / "hero_ref.jpg").write_bytes(hero_bytes)
    logger.info("Locked Hero Reference via %s (%.1f KB)", label, len(hero_bytes) / 1024.0)
    time.sleep(1.2)

    # Step 2: Generate Side Character Reference Portrait (input_image_1)
    side_prompt = f"Clean cinematic close-up portrait of {_clean_prompt(side_desc)}, neutral movie lighting, {active_style}"
    label, side_bytes = _generate_resilient(
        primary_prompt=side_prompt,
        safe_prompt=f"{SAFE_SIDE_FALLBACK}, {active_style}",
        width=768,
        height=1024,
        seed=story_seed + 1,
        ref_images=None,
        tag="side_ref",
    )
    (art_dir / "side_ref.jpg").write_bytes(side_bytes)
    logger.info("Locked Side-Char Reference via %s (%.1f KB)", label, len(side_bytes) / 1024.0)

    # Step 3: Generate all 6 Story Scenes conditioned on Hero (+ Side Char when present)
    paths: list[str] = []
    clean_setting = _clean_prompt(setting_bible)
    for idx, sc in enumerate(scenes, start=1):
        time.sleep(1.5)
        has_side = bool(sc.get("has_side_character", False))
        refs = [("hero_ref.jpg", hero_bytes)]
        ref_note = "Keep the EXACT same face, hair, and outfit of the main person from reference image 1."
        if has_side:
            refs.append(("side_ref.jpg", side_bytes))
            ref_note = "Keep the EXACT same faces, hair, and outfits of the main person from reference image 1 and the second person from reference image 2."

        scene_prompt = (
            f"{_clean_prompt(sc.get('scene_action', ''))}. "
            f"Setting: {clean_setting}. "
            f"{ref_note} {active_style}"
        )
        safe_scene_prompt = (
            f"Suspenseful cinematic thriller movie still, dramatic moment in {clean_setting or 'a modern architectural lobby'}, "
            f"{ref_note} {active_style}"
        )
        fname = f"scene_{idx}.jpg"
        dest = art_dir / fname
        label, img_bytes = _generate_resilient(
            primary_prompt=scene_prompt,
            safe_prompt=safe_scene_prompt,
            width=768,
            height=1344,
            seed=story_seed + 10 + idx,
            ref_images=refs,
            tag=f"scene_{idx}",
        )
        logger.info("Face-Locked Scene %d/%d ready via %s (%.1f KB)", idx, len(scenes), label, len(img_bytes) / 1024.0)
        dest.write_bytes(img_bytes)
        paths.append(f"art/{fname}")
    return paths
