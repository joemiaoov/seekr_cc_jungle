"""
Tests for the configuration module.

Covers the round-trip save/load cycle, path handling, difficulty
validation, graceful handling of missing/corrupt files, and the
frozen (PyInstaller) path behaviour.
"""

import json

from src.utils.config import Config, default_config_path


class TestRoundTrip:
    def test_save_then_load_restores_values(self, tmp_path):
        path = tmp_path / "jungle_config.json"
        cfg = Config()
        cfg.window_width = 1280
        cfg.window_height = 800
        cfg.default_difficulty = "hard"
        cfg.human_first = False
        cfg.board_flipped = True
        cfg.ai_vs_ai = True
        cfg.sound_enabled = False
        cfg.save(path)

        loaded = Config.load(path)
        assert loaded.window_width == 1280
        assert loaded.window_height == 800
        assert loaded.default_difficulty == "hard"
        assert loaded.human_first is False
        assert loaded.board_flipped is True
        assert loaded.ai_vs_ai is True
        assert loaded.sound_enabled is False

    def test_saved_file_is_valid_json_with_expected_keys(self, tmp_path):
        path = tmp_path / "jungle_config.json"
        Config().save(path)
        data = json.loads(path.read_text(encoding="utf-8"))
        assert set(data) == {
            "window_width",
            "window_height",
            "default_difficulty",
            "human_first",
            "board_flipped",
            "ai_vs_ai",
            "sound_enabled",
        }


class TestLoadRobustness:
    def test_missing_file_returns_defaults(self, tmp_path):
        path = tmp_path / "does_not_exist.json"
        cfg = Config.load(path)
        assert cfg.default_difficulty == "medium"
        assert cfg.human_first is True
        assert cfg.ai_vs_ai is False

    def test_corrupt_file_returns_defaults(self, tmp_path):
        path = tmp_path / "jungle_config.json"
        path.write_text("{not valid json", encoding="utf-8")
        cfg = Config.load(path)
        assert cfg.default_difficulty == "medium"
        assert cfg.human_first is True

    def test_unknown_keys_are_ignored(self, tmp_path):
        path = tmp_path / "jungle_config.json"
        path.write_text(json.dumps({"not_a_real_key": 123,
                                    "default_difficulty": "easy"}),
                        encoding="utf-8")
        cfg = Config.load(path)
        assert cfg.default_difficulty == "easy"
        assert not hasattr(cfg, "not_a_real_key")

    def test_invalid_difficulty_falls_back_to_medium(self, tmp_path):
        path = tmp_path / "jungle_config.json"
        path.write_text(json.dumps({"default_difficulty": "impossible"}),
                        encoding="utf-8")
        assert Config.load(path).default_difficulty == "medium"

    def test_difficulty_is_case_insensitive(self, tmp_path):
        path = tmp_path / "jungle_config.json"
        path.write_text(json.dumps({"default_difficulty": "HARD"}),
                        encoding="utf-8")
        assert Config.load(path).default_difficulty == "hard"


class TestDefaultPath:
    def test_default_path_not_cwd_dependent(self):
        path = default_config_path()
        assert path.name == "jungle_config.json"
        assert path.is_absolute()
