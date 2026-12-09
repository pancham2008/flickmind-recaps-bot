"""Unit tests for FlickMind v3 Anti-Repetition & Anti-AI-Slop Recap Factory."""

import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from main import build_highlighted_caption_chunks, build_zero_gap_scenes
from src.anti_repetition import sanitize_title, validate_recap_candidate
from src.anti_slop_engine import (
    CAST_ARCHETYPES,
    RECAP_VISUAL_STYLES,
    RECAP_VOICE_PROFILES,
    choose_cast_archetype,
    choose_visual_style,
    choose_voice_profile,
    inspect_frames_with_gemini_vision,
)
from src.generate_art import _get_cf_accounts, build_multipart_body
from src.generate_script import RECAP_PILLARS, choose_pillar_rotated
from src.generate_voice import _ordered_voices
from src.render_video import build_thriller_pulse_bgm, pick_bgm_track


class TestFlickMindFactory(unittest.TestCase):
    def test_five_recap_pillars(self) -> None:
        self.assertEqual(len(RECAP_PILLARS), 5)

    def test_multipart_reference_image_builder(self) -> None:
        body, ctype = build_multipart_body({"prompt": "hero in neon rain"}, [("input_image_0", "hero_ref.jpg", b"FAKEJPG", "image/jpeg")])
        self.assertIn("multipart/form-data; boundary=", ctype)
        self.assertIn(b'name="input_image_0"', body)
        self.assertIn(b"FAKEJPG", body)

    def test_zero_gap_scenes(self) -> None:
        imgs = [f"art/scene_{i+1}.jpg" for i in range(6)]
        timings = [{"start": i * 5.0, "end": i * 5.0 + 4.7, "duration": 4.7} for i in range(8)]
        payload = build_zero_gap_scenes(imgs, timings, 44.0)
        self.assertEqual(payload[0]["start"], 0.0)
        self.assertEqual(payload[-1]["end"], 44.0)
        for i in range(len(payload) - 1):
            self.assertEqual(payload[i]["end"], payload[i + 1]["start"])

    def test_red_word_highlighter(self) -> None:
        segs = ["He noticed one hidden note on the receipt."]
        timings = [{"start": 0.0, "end": 3.0, "duration": 3.0}]
        chunks = build_highlighted_caption_chunks(segs, timings, words_per_chunk=3)
        self.assertGreaterEqual(len(chunks), 2)
        self.assertTrue(all("highlightIndex" in c for c in chunks))

    def test_bgm_and_thriller_pulse(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            bgm = Path(td) / "bgm"
            bgm.mkdir()
            self.assertIsNone(pick_bgm_track(bgm))
            wav_out = Path(td) / "pulse.wav"
            build_thriller_pulse_bgm(10.0, wav_out)
            self.assertGreater(wav_out.stat().st_size, 50_000)

    def test_burned_recap_tropes_blocked(self) -> None:
        bad = [
            {"title": "One Observation Saves Him #Shorts", "hook": "Locked inside...", "topic_slug": "obs-saves", "scenes": []},
            {"title": "One Question, One Clue Saves Him #Shorts", "hook": "A tense room...", "topic_slug": "clue-saves", "scenes": []},
            {"title": "The Janitor Who Owned the Empire #Shorts", "hook": "They mocked him...", "topic_slug": "janitor-boss", "scenes": []},
        ]
        for cand in bad:
            ok, reason = validate_recap_candidate(cand, history=[], used_topics=[])
            self.assertFalse(ok)
            self.assertTrue(reason.startswith("burned_trope:"), reason)

    def test_history_overlap_and_ceo_ban(self) -> None:
        now_iso = datetime.now(timezone.utc).isoformat()
        history = [{"title": "The Inverted Receipt Exposed the Auction Fraud #Shorts", "topic": "inverted-receipt-auction", "published_at": now_iso}]
        dup = {
            "title": "Inverted Receipt Exposes Auction Fraud #Shorts",
            "hook": "She spotted an inverted receipt at the auction.",
            "topic_slug": "auction-receipt-fraud",
            "scenes": [{"narration": "The auction house had been swapping paintings."}],
        }
        ok, reason = validate_recap_candidate(dup, history=history, used_topics=[])
        self.assertFalse(ok)
        self.assertIn("history_", reason)

        fresh = {
            "title": "Why the Sleeper Train Stopped 12 Miles Early #Shorts",
            "hook": "The conductor locked cabin four right after the snowstorm hit.",
            "topic_slug": "sleeper-train-cabin-four",
            "scenes": [{"narration": "Only one passenger held a boarding pass printed in Vienna."}],
        }
        ok_fresh, _ = validate_recap_candidate(fresh, history=history, used_topics=[])
        self.assertTrue(ok_fresh)

        ok_ceo, ceo_reason = validate_recap_candidate(fresh, history=[], used_topics=[], directives={"banned_topics": ["sleeper train"]})
        self.assertFalse(ok_ceo)
        self.assertTrue(ceo_reason.startswith("ceo_banned:"))

    def test_title_sanitizer_strips_snake_case(self) -> None:
        cleaned = sanitize_title("Shocking survival_mindgame Ending")
        self.assertNotIn("survival_mindgame", cleaned)
        self.assertIn("#Shorts", cleaned)

    def test_pillar_rotation_never_repeats_consecutive(self) -> None:
        history = [{"pillar": "survival_mindgame", "views": 9999}]
        for _ in range(25):
            self.assertNotEqual(choose_pillar_rotated(history=history), "survival_mindgame")

    def test_cast_style_and_voice_rotation(self) -> None:
        self.assertEqual(len(CAST_ARCHETYPES), 6)
        self.assertEqual(len(RECAP_VISUAL_STYLES), 4)
        self.assertEqual(len(RECAP_VOICE_PROFILES), 3)
        hist = [
            {"cast_archetype": "east_asian_architect_f", "visual_style": "warm_amber_noir", "voice_profile": "steffan_thriller"},
            {"cast_archetype": "silver_fox_auditor_m", "visual_style": "overcast_scandi_daylight", "voice_profile": "guy_noir"},
            {"cast_archetype": "black_journalist_f", "visual_style": "golden_hour_anamorphic", "voice_profile": "eric_crisp"},
        ]
        for _ in range(15):
            cast = choose_cast_archetype(hist)
            self.assertNotIn(cast["id"], {"east_asian_architect_f", "silver_fox_auditor_m", "black_journalist_f"})
            st = choose_visual_style(hist)
            self.assertNotIn(st["id"], {"overcast_scandi_daylight", "golden_hour_anamorphic"})
            vp = choose_voice_profile(hist)
            self.assertNotEqual(vp["id"], "eric_crisp")
        ordered = _ordered_voices(("en-US-EricNeural", "+2%", "+1Hz"))
        self.assertEqual(ordered[0][0], "en-US-EricNeural")
        self.assertEqual(len(ordered), 3)

    def test_three_cloudflare_accounts_failover(self) -> None:
        env = {
            "CLOUDFLARE_ACCOUNT_ID": "a1", "CLOUDFLARE_API_TOKEN": "t1",
            "CLOUDFLARE_ACCOUNT_ID_2": "a2", "CLOUDFLARE_API_TOKEN_2": "t2",
            "CLOUDFLARE_ACCOUNT_ID_3": "a3", "CLOUDFLARE_API_TOKEN_3": "t3",
        }
        with mock.patch.dict(os.environ, env, clear=False):
            accs = _get_cf_accounts()
            self.assertEqual([a[0] for a in accs], ["CF#1", "CF#2", "CF#3"])

    def test_vision_inspector_skips_without_key(self) -> None:
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": ""}, clear=False):
            res = inspect_frames_with_gemini_vision([], title="Test", style_id="warm_amber_noir")
            self.assertEqual(res["status"], "skipped")


if __name__ == "__main__":
    unittest.main()
