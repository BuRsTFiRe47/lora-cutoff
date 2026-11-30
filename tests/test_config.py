import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from lora_cutoff import config


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.app = self.tmp / "app"
        self.legacy_base = self.tmp / "legacy"
        env = {
            "APPDATA": str(self.legacy_base),
            "XDG_CONFIG_HOME": str(self.legacy_base),
        }
        self._env = mock.patch.dict(os.environ, env)
        self._env.start()
        os.environ.pop(config.ENV_DIR, None)
        self._app = mock.patch.object(config, "app_dir", lambda: self.app)
        self._app.start()
        config.config_dir.cache_clear()
        config.MIGRATED = False
        self.legacy = self.legacy_base / "LoraCutoff"

    def tearDown(self):
        self._app.stop()
        self._env.stop()
        config.config_dir.cache_clear()
        config.MIGRATED = False
        self._tmp.cleanup()

    def test_saves_next_to_app(self):
        cfg = config.load()
        cfg["folder"] = "D:/Lora"
        config.save(cfg)
        self.assertTrue((self.app / "config.json").exists())
        self.assertFalse((self.app / "config.json.tmp").exists())
        self.assertEqual(config.load()["folder"], "D:/Lora")

    def test_legacy_settings_are_moved_and_old_ones_deleted(self):
        self.legacy.mkdir(parents=True)
        (self.legacy / "config.json").write_text('{"folder": "E:/Old", "lang": "en"}', encoding="utf-8")
        (self.legacy / "error.log").write_text("boom", encoding="utf-8")
        cfg = config.load()
        self.assertEqual((cfg["folder"], cfg["lang"]), ("E:/Old", "en"))
        self.assertTrue(config.MIGRATED)
        self.assertTrue((self.app / "config.json").exists())
        self.assertEqual((self.app / "error.log").read_text(encoding="utf-8"), "boom")
        self.assertFalse((self.legacy / "config.json").exists())
        self.assertFalse(self.legacy.exists())          # empty folder removed too

    def test_existing_new_config_wins_and_legacy_is_left_alone(self):
        self.app.mkdir(parents=True)
        (self.app / "config.json").write_text('{"folder": "new"}', encoding="utf-8")
        self.legacy.mkdir(parents=True)
        (self.legacy / "config.json").write_text('{"folder": "old"}', encoding="utf-8")
        self.assertEqual(config.load()["folder"], "new")
        self.assertFalse(config.MIGRATED)
        self.assertTrue((self.legacy / "config.json").exists())

    def test_unwritable_app_dir_falls_back_to_legacy_location(self):
        blocker = self.tmp / "blocker"
        blocker.write_text("i am a file", encoding="utf-8")
        with mock.patch.object(config, "app_dir", lambda: blocker / "sub"):
            config.config_dir.cache_clear()
            self.legacy.mkdir(parents=True)
            (self.legacy / "config.json").write_text('{"folder": "keep"}', encoding="utf-8")
            self.assertEqual(config.config_dir(), self.legacy)
            self.assertEqual(config.load()["folder"], "keep")
            self.assertFalse(config.MIGRATED)
            self.assertTrue((self.legacy / "config.json").exists())   # nothing deleted

    def test_broken_json_gives_defaults(self):
        self.app.mkdir(parents=True)
        (self.app / "config.json").write_text("{not json", encoding="utf-8")
        self.assertEqual(config.load()["lang"], "tr")


if __name__ == "__main__":
    unittest.main()
