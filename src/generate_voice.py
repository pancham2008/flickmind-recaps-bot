"""Energetic, crisp Movie-Recap narrator with rotating anti-slop voice profiles & studio EQ."""

from __future__ import annotations

import asyncio
import re
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

from src.utils import get_logger

logger = get_logger("recap_voice")

RECAP_VOICES = [
    ("en-US-SteffanNeural", "+3%", "+0Hz"),
    ("en-US-GuyNeural", "+2%", "+0Hz"),
    ("en-US-EricNeural", "+2%", "+0Hz"),
]


def _clean_tts_text(text: str) -> str:
    txt = str(text or "")
    txt = txt.replace("\u2014", ", ").replace("\u2013", ", ").replace("\u2018", "'").replace("\u2019", "'")
    txt = txt.replace("\u201c", '"').replace("\u201d", '"')
    txt = re.sub(r"[^\x20-\x7E]", " ", txt)
    txt = re.sub(r"\s{2,}", " ", txt).strip()
    return txt or "Nobody noticed the hidden clue until it was too late."


def _probe_duration(path: Path) -> float:
    return max(0.6, float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(path)], text=True).strip()))


async def _synth_once(text: str, voice: str, rate: str, pitch: str, out_mp3: Path) -> None:
    import edge_tts

    await edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch).save(str(out_mp3))


def _ordered_voices(preferred_voice: tuple[str, str, str] | None = None) -> list[tuple[str, str, str]]:
    if not preferred_voice:
        return list(RECAP_VOICES)
    ordered = [preferred_voice]
    for item in RECAP_VOICES:
        if item[0] != preferred_voice[0]:
            ordered.append(item)
    return ordered


def _synth_with_retry(
    text: str,
    out_mp3: Path,
    preferred_voice: tuple[str, str, str] | None = None,
) -> str:
    clean = _clean_tts_text(text)
    last_err: Exception | None = None
    for idx, (v, r, p) in enumerate(_ordered_voices(preferred_voice), start=1):
        try:
            if idx > 1:
                time.sleep(1.2)
            asyncio.run(_synth_once(clean, v, r, p, out_mp3))
            if out_mp3.exists() and out_mp3.stat().st_size > 1000:
                return v
        except Exception as exc:
            last_err = exc
            logger.warning("Edge-TTS attempt #%d (%s) failed: %s", idx, v, exc)
    raise RuntimeError(f"Edge-TTS failed across all voices: {last_err}")


def generate_recap_voiceover(
    segments: list[str],
    mp3_path: Path,
    preferred_voice: tuple[str, str, str] | None = None,
) -> dict[str, Any]:
    mp3_path.parent.mkdir(parents=True, exist_ok=True)
    timings: list[dict[str, float]] = []
    with tempfile.TemporaryDirectory(prefix="recap_tts_") as td:
        tmp = Path(td)
        concat_lines: list[str] = []
        cursor = 0.0
        used_voice = preferred_voice[0] if preferred_voice else RECAP_VOICES[0][0]
        for i, seg_text in enumerate(segments):
            p_mp3 = tmp / f"s_{i}.mp3"
            p_wav = tmp / f"s_{i}.wav"
            used_voice = _synth_with_retry(seg_text, p_mp3, preferred_voice=preferred_voice)
            subprocess.run(
                ["ffmpeg", "-y", "-i", str(p_mp3), "-af", "silenceremove=start_periods=1:start_silence=0.04:start_threshold=-45dB,areverse,silenceremove=start_periods=1:start_silence=0.05:start_threshold=-45dB,areverse", "-ar", "24000", "-ac", "1", str(p_wav)],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            dur = _probe_duration(p_wav)
            timings.append({"start": round(cursor, 2), "end": round(cursor + dur, 2), "duration": round(dur, 2)})
            concat_lines.append(f"file '{p_wav.as_posix()}'")
            cursor += dur
            if i < len(segments) - 1:
                pause = 0.38 if i == len(segments) - 2 else (0.20 if i == 0 else 0.09)
                g_wav = tmp / f"gap_{i}.wav"
                subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", f"{pause:.2f}", str(g_wav)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                concat_lines.append(f"file '{g_wav.as_posix()}'")
                cursor += pause

        concat = tmp / "concat.txt"
        concat.write_text("\n".join(concat_lines) + "\n", encoding="utf-8")
        raw_wav = tmp / "raw.wav"
        subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat), "-c:a", "pcm_s16le", str(raw_wav)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        studio_af = "highpass=f=85,lowshelf=g=2.5:f=180,acompressor=threshold=-17dB:ratio=2.4:attack=12:release=150,loudnorm=I=-15:TP=-1.5:LRA=8"
        subprocess.run(["ffmpeg", "-y", "-i", str(raw_wav), "-af", studio_af, "-c:a", "libmp3lame", "-b:a", "192k", str(mp3_path)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    total_sec = round(cursor + 0.8, 2)
    twist_start = timings[-1]["start"] if timings else max(1.0, total_sec - 5.0)
    logger.info("Synthesized recap voiceover (%s): %.1fs total", used_voice, total_sec)
    return {"durationSec": total_sec, "twistStartSec": twist_start, "timings": timings, "voice": used_voice}
