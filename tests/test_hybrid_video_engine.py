"""Unit tests for Universal 3-Tier Auto-Switch Hybrid AI Video Engine."""
import tempfile
import unittest
from pathlib import Path

from src.hybrid_video_engine import (
    is_hybrid_video_enabled,
    select_hero_scene_indices,
    upgrade_hero_scenes_to_video,
)


class TestHybridVideoEngine(unittest.TestCase):
    def test_select_hero_scene_indices_picks_hook_and_climax(self):
        self.assertEqual(select_hero_scene_indices(6, max_hero=2), [0, 5])
        self.assertEqual(select_hero_scene_indices(1, max_hero=2), [0])
        self.assertEqual(select_hero_scene_indices(0, max_hero=2), [])

    def test_ceo_master_switch_respected(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "config").mkdir()
            (root / "config" / "ceo_directives.json").write_text('{"hybrid_video_enabled": false}', encoding="utf-8")
            self.assertFalse(is_hybrid_video_enabled(root))

    def test_graceful_tier3_fallback_without_accounts(self):
        with tempfile.TemporaryDirectory() as td:
            pub = Path(td) / "public"
            (pub / "art").mkdir(parents=True)
            (pub / "art" / "scene_1.jpg").write_bytes(b"fakejpg")
            (pub / "art" / "scene_2.jpg").write_bytes(b"fakejpg")
            payload = [
                {"img": "art/scene_1.jpg", "caption": "Hook", "start": 0.0, "end": 5.0},
                {"img": "art/scene_2.jpg", "caption": "Twist", "start": 5.0, "end": 10.0},
            ]
            meta = [{"image_prompt": "Dark hallway"}, {"image_prompt": "Shadow behind door"}]
            res = upgrade_hero_scenes_to_video(payload, meta, pub, max_hero=2, repo_root=Path(td))
            self.assertTrue(res["enabled"])
            self.assertEqual(payload[0]["vfxMode"], "horror_25d_vfx")
            self.assertEqual(payload[1]["vfxMode"], "horror_25d_vfx")


if __name__ == "__main__":
    unittest.main()
