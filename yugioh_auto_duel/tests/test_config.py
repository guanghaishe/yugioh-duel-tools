import sys
import tempfile
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from config.Config import Config  # noqa: E402


class ConfigTest(unittest.TestCase):
    def test_duelist_road_area_settings_default_when_missing_or_invalid(self):
        with tempfile.TemporaryDirectory() as directory:
            config_path = Path(directory) / "config.txt"
            for settings in (
                "",
                "duelist_road_switch_area = invalid\nduelist_road_laps_before_switch = 0\n",
            ):
                with self.subTest(settings=settings):
                    config_path.write_text(f"[Settings]\n{settings}", encoding="utf-8")
                    config = Config(config_path)
                    self.assertTrue(config.duelist_road_switch_area)
                    self.assertEqual(config.duelist_road_laps_before_switch, 2)

    def test_passer_timeout_defaults_and_invalid_values(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            config_path = Path(temporary_directory) / "config.txt"
            for value in (None, "", "abc", "0", "-2", "1.5", "%invalid", "True"):
                with self.subTest(value=value):
                    content = "[Settings]\nduel_times = 7\n"
                    if value is not None:
                        content += (
                            f"passer_duel_first_run_timeout_minutes = {value}\n"
                            f"passer_duel_subsequent_run_timeout_minutes = {value}\n"
                        )
                    config_path.write_text(content, encoding="utf-8")
                    config = Config(str(config_path))
                    self.assertEqual(config.passer_duel_first_run_timeout_minutes, 45)
                    self.assertEqual(config.passer_duel_subsequent_run_timeout_minutes, 15)
                    self.assertEqual(config.duel_times, 7)

    def test_manual_passer_timeouts_survive_ui_save_and_reload(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            config_path = Path(temporary_directory) / "config.txt"
            config_path.write_text(
                "[Settings]\npasser_duel_first_run_timeout_minutes = 60\n"
                "passer_duel_subsequent_run_timeout_minutes = 20\n",
                encoding="utf-8",
            )
            config = Config(str(config_path))
            self.assertEqual(config.passer_duel_first_run_timeout_minutes, 60)
            self.assertEqual(config.passer_duel_subsequent_run_timeout_minutes, 20)
            config.duel_times = 5
            config.save()
            reloaded = Config(str(config_path))
            self.assertEqual(reloaded.passer_duel_first_run_timeout_minutes, 60)
            self.assertEqual(reloaded.passer_duel_subsequent_run_timeout_minutes, 20)

    def test_save_and_reload_ui_settings(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            config_path = Path(temporary_directory) / "config.txt"
            config = Config(str(config_path))
            config.duel_type = "portal_duel"
            config.duel_times = 25
            config.use_duel_orb = True
            config.duel_orb_count = 3
            config.if_special_event_duel = True
            config.portal_duel_return_world_idx = 4
            config.portal_duel_return_to_world = False
            config.portal_duel_return_every = 3
            config.rescue_duel_summons_per_rescue = 4
            config.rescue_duel_use_duel_disk = True
            config.portal_duel_clean_passer_on_insufficient_items = False
            config.passer_duel_return_world_idx = 2
            config.special_event_duel_return_world_idx = 5
            config.yugioh_auto_duel_feishu_webhook_url = "https://example.test/hook/project"
            config.card_convert_rarity = "SR"
            config.save()

            loaded_config = Config(str(config_path))

            self.assertEqual(loaded_config.duel_type, "portal_duel")
            self.assertEqual(loaded_config.duel_times, 25)
            self.assertTrue(loaded_config.use_duel_orb)
            self.assertEqual(loaded_config.duel_orb_count, 3)
            self.assertTrue(loaded_config.if_special_event_duel)
            self.assertEqual(loaded_config.portal_duel_return_world_idx, 4)
            self.assertFalse(loaded_config.portal_duel_return_to_world)
            self.assertEqual(loaded_config.portal_duel_return_every, 3)
            self.assertEqual(loaded_config.rescue_duel_summons_per_rescue, 4)
            self.assertTrue(loaded_config.rescue_duel_use_duel_disk)
            self.assertFalse(loaded_config.portal_duel_clean_passer_on_insufficient_items)
            self.assertEqual(loaded_config.passer_duel_return_world_idx, 2)
            self.assertEqual(loaded_config.special_event_duel_return_world_idx, 5)
            self.assertEqual(
                loaded_config.yugioh_auto_duel_feishu_webhook_url,
                "https://example.test/hook/project",
            )
            self.assertEqual(loaded_config.card_convert_rarity, "SR")

    def test_portal_return_defaults_to_true_for_old_config(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            config_path = Path(temporary_directory) / "config.txt"
            config_path.write_text("[Settings]\nduel_type = portal_duel\n", encoding="utf-8")
            config = Config(str(config_path))
            self.assertTrue(config.portal_duel_return_to_world)
            self.assertEqual(config.portal_duel_return_every, 1)
            config.save()
            self.assertTrue(Config(str(config_path)).portal_duel_return_to_world)
            self.assertEqual(Config(str(config_path)).portal_duel_return_every, 1)

    def test_invalid_portal_interval_loads_safe_default(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            config_path = Path(temporary_directory) / "config.txt"
            for interval in ("", "abc", "0", "-2", "1.5"):
                with self.subTest(interval=interval):
                    config_path.write_text(
                        f"[Settings]\nportal_duel_return_every = {interval}\n", encoding="utf-8"
                    )
                    self.assertEqual(Config(str(config_path)).portal_duel_return_every, 1)

    def test_missing_rescue_summons_loads_default(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            config_path = Path(temporary_directory) / "config.txt"
            config_path.write_text("[Settings]\nduel_times = 7\n", encoding="utf-8")
            config = Config(str(config_path))
            self.assertEqual(config.rescue_duel_summons_per_rescue, 1)
            self.assertEqual(config.duel_times, 7)
            config.save()
            self.assertEqual(Config(str(config_path)).rescue_duel_summons_per_rescue, 1)

    def test_missing_rescue_duel_disk_defaults_to_disabled(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            config_path = Path(temporary_directory) / "config.txt"
            for content in ("", "[Settings]\nduel_times = 7\n"):
                with self.subTest(content=content):
                    config_path.write_text(content, encoding="utf-8")
                    config = Config(str(config_path))
                    self.assertFalse(config.rescue_duel_use_duel_disk)
                    config.save()
                    self.assertFalse(Config(str(config_path)).rescue_duel_use_duel_disk)

    def test_rescue_duel_disk_boolean_values_and_disable_roundtrip(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            config_path = Path(temporary_directory) / "config.txt"
            for value, enabled in (("True", True), ("yes", True), ("1", True),
                                   ("False", False), ("off", False), ("0", False)):
                with self.subTest(value=value):
                    config_path.write_text(
                        f"[Settings]\nrescue_duel_use_duel_disk = {value}\n",
                        encoding="utf-8",
                    )
                    config = Config(str(config_path))
                    self.assertIs(config.rescue_duel_use_duel_disk, enabled)
                    config.rescue_duel_use_duel_disk = False
                    config.save()
                    self.assertFalse(Config(str(config_path)).rescue_duel_use_duel_disk)

    def test_invalid_rescue_duel_disk_defaults_to_disabled_without_losing_settings(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            config_path = Path(temporary_directory) / "config.txt"
            for value in ("", "abc", "2", "-1", "%invalid"):
                with self.subTest(value=value):
                    config_path.write_text(
                        f"[Settings]\nrescue_duel_use_duel_disk = {value}\n"
                        "duel_times = 7\nrescue_duel_summons_per_rescue = 3\n",
                        encoding="utf-8",
                    )
                    config = Config(str(config_path))
                    self.assertFalse(config.rescue_duel_use_duel_disk)
                    self.assertEqual(config.duel_times, 7)
                    self.assertEqual(config.rescue_duel_summons_per_rescue, 3)

    def test_invalid_rescue_summons_loads_default(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            config_path = Path(temporary_directory) / "config.txt"
            for value in ("", "abc", "0", "-2", "1.5", "%invalid", "True"):
                with self.subTest(value=value):
                    config_path.write_text(
                        f"[Settings]\nrescue_duel_summons_per_rescue = {value}\n"
                        "duel_times = 7\n", encoding="utf-8"
                    )
                    config = Config(str(config_path))
                    self.assertEqual(config.rescue_duel_summons_per_rescue, 1)
                    self.assertEqual(config.duel_times, 7)

    def test_invalid_rescue_summons_save_does_not_write(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            config_path = Path(temporary_directory) / "config.txt"
            original = "[Settings]\nduel_times = 7\n"
            config_path.write_text(original, encoding="utf-8")
            config = Config(str(config_path))
            for value in ("", "abc", 0, -2, 1.5, True):
                with self.subTest(value=value):
                    config.rescue_duel_summons_per_rescue = value
                    with self.assertRaises(ValueError):
                        config.save()
                    self.assertEqual(config_path.read_text(encoding="utf-8"), original)

    def test_invalid_card_convert_rarity_falls_back_to_r(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            config_path = Path(temporary_directory) / "config.txt"
            config_path.write_text(
                "[Settings]\ncard_convert_rarity = invalid\n",
                encoding="utf-8",
            )

            config = Config(str(config_path))

            self.assertEqual(config.card_convert_rarity, "R")

    def test_missing_card_convert_rarity_falls_back_to_r(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            config_path = Path(temporary_directory) / "config.txt"
            config_path.write_text("[Settings]\n", encoding="utf-8")

            config = Config(str(config_path))

            self.assertEqual(config.card_convert_rarity, "R")

    def test_read_and_save_utf8_config_with_chinese_content(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            config_path = Path(temporary_directory) / "config.txt"
            config_path.write_text(
                "# 中文配置注释\n"
                "[Settings]\n"
                "duel_type = 路人决斗\n"
                "duel_times = 3\n"
                "yugioh_auto_duel_feishu_webhook_url = https://example.test/hook/project\n",
                encoding="utf-8",
            )

            config = Config(str(config_path))
            self.assertEqual(config.duel_type, "路人决斗")
            self.assertEqual(config.duel_times, 3)

            config.duel_times = 4
            config.save()

            saved_content = config_path.read_text(encoding="utf-8")
            self.assertIn("duel_type = 路人决斗", saved_content)
            reloaded_config = Config(str(config_path))
            self.assertEqual(reloaded_config.duel_type, "路人决斗")
            self.assertEqual(reloaded_config.duel_times, 4)


if __name__ == "__main__":
    unittest.main()
