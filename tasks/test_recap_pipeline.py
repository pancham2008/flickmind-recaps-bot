"""Unit tests for FlickMind Face-Locked Cinematic Recap Factory."""

import tempfile
import unittest
from pathlib import Path

from main import build_highlighted_caption_chunks, build_zero_gap_scenes
from src.generate_art import build_multipart_body
from src.generate_script import RECAP_PILLARS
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


if __name__ == "__main__":
    unittest.main()
