"""Generate Face-Locked Cinematic Scenes via Cloudflare FLUX.2 [klein] 4B (input_image_0 Hero + input_image_1 Side Char)."""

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


def _get_cf_accounts() -> list[tuple[str, str, str]]:
    accs = []
    if os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip() and os.environ.get("CLOUDFLARE_API_TOKEN", "").strip():
        accs.append(("CF#1", os.environ["CLOUDFLARE_ACCOUNT_ID"].strip(), os.environ["CLOUDFLARE_API_TOKEN"].strip()))
    if os.environ.get("CLOUDFLARE_ACCOUNT_ID_2", "").strip() and os.environ.get("CLOUDFLARE_API_TOKEN_2", "").strip():
        accs.append(("CF#2", os.environ["CLOUDFLARE_ACCOUNT_ID_2"].strip(), os.environ["CLOUDFLARE_API_TOKEN_2"].strip()))
    return accs


def _clean_prompt(raw: str) -> str:
    txt = re.sub(r"[\r\n\t\"`]+", " ", str(raw or "")).strip()
    return re.sub(r"\s{2,}", " ", txt)[:900]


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
    fields = {"prompt": prompt[:1400], "width": str(width), "height": str(height)}
    if seed is not None:
        fields["seed"] = str(seed)
    files: list[tuple[str, str, bytes, str]] = []
    for i, (fname, data) in enumerate((ref_images or [])[:4]):
        files.append((f"input_image_{i}", fname, data, "image/jpeg"))
    body, content_type = build_multipart_body(fields, files)
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Authorization": f"Bearer {tok}", "Content-Type": content_type, "User-Agent": "flickmind-bot/1.0"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=75) as resp:
        return _decode_cf_image(resp.read(), resp.headers.get("Content-Type", ""))


def _call_flux1_fallback(acc_id: str, tok: str, prompt: str) -> bytes:
    url = f"https://api.cloudflare.com/client/v4/accounts/{acc_id}/ai/run/@cf/black-forest-labs/flux-1-schnell"
    req = urllib.request.Request(
        url,
        data=json.dumps({"prompt": prompt[:1200], "steps": 5}).encode("utf-8"),
        headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json", "User-Agent": "flickmind-bot/1.0"},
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
) -> list[str]:
    """Generate locked Hero + Side Character references, then render all 6 scenes conditioned on them."""
    art_dir.mkdir(parents=True, exist_ok=True)
    accounts = _get_cf_accounts()
    if not accounts:
        raise RuntimeError("CLOUDFLARE_ACCOUNT_ID / CLOUDFLARE_API_TOKEN missing.")

    story_seed = random.randint(1000, 99999)
    active = 0

    def _run_with_account_fallback(fn_call):
        nonlocal active
        while active < len(accounts):
            label, aid, tok = accounts[active]
            try:
                return label, fn_call(aid, tok)
            except urllib.error.HTTPError as err:
                if err.code == 429:
                    logger.warning("[%s] 429 quota hit — switching backup account...", label)
                    active += 1
                else:
                    raise
        raise RuntimeError("All Cloudflare accounts exhausted (429).")

    # Step 1: Generate Hero Reference Portrait (input_image_0)
    hero_prompt = f"Clean cinematic close-up portrait of {_clean_prompt(hero_desc)}, neutral dramatic movie lighting, {CINEMA_STYLE}"
    label, hero_bytes = _run_with_account_fallback(
        lambda aid, tok: _call_flux2_klein(aid, tok, hero_prompt, width=768, height=1024, seed=story_seed)
    )
    (art_dir / "hero_ref.jpg").write_bytes(hero_bytes)
    logger.info("Locked Hero Reference via %s (%.1f KB)", label, len(hero_bytes) / 1024.0)
    time.sleep(1.2)

    # Step 2: Generate Side Character Reference Portrait (input_image_1)
    side_prompt = f"Clean cinematic close-up portrait of {_clean_prompt(side_desc)}, neutral dramatic movie lighting, {CINEMA_STYLE}"
    label, side_bytes = _run_with_account_fallback(
        lambda aid, tok: _call_flux2_klein(aid, tok, side_prompt, width=768, height=1024, seed=story_seed + 1)
    )
    (art_dir / "side_ref.jpg").write_bytes(side_bytes)
    logger.info("Locked Side-Char Reference via %s (%.1f KB)", label, len(side_bytes) / 1024.0)

    # Step 3: Generate all 6 Story Scenes conditioned on Hero (+ Side Char when present)
    paths: list[str] = []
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
            f"Setting: {_clean_prompt(setting_bible)}. "
            f"{ref_note} {CINEMA_STYLE}"
        )
        fname = f"scene_{idx}.jpg"
        dest = art_dir / fname
        try:
            label, img_bytes = _run_with_account_fallback(
                lambda aid, tok: _call_flux2_klein(
                    aid, tok, scene_prompt, width=768, height=1344, seed=story_seed + 10 + idx, ref_images=refs
                )
            )
            logger.info("Face-Locked Scene %d/%d ready via %s FLUX.2-klein (%.1f KB)", idx, len(scenes), label, len(img_bytes) / 1024.0)
        except Exception as exc:
            logger.warning("FLUX.2-klein failed on scene %d (%s) — falling back to FLUX.1-schnell.", idx, exc)
            safe_p = f"Cinematic moody movie still of {_clean_prompt(hero_desc)} in {_clean_prompt(setting_bible)}, {CINEMA_STYLE}"
            label, img_bytes = _run_with_account_fallback(lambda aid, tok: _call_flux1_fallback(aid, tok, safe_p))
            logger.info("Scene %d/%d ready via %s FLUX.1 fallback (%.1f KB)", idx, len(scenes), label, len(img_bytes) / 1024.0)

        dest.write_bytes(img_bytes)
        paths.append(f"art/{fname}")
    return paths
