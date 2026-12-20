import json, os, tempfile, unittest
from config_manager import (ConfigManager, validate_config, validate_observer, ObserverConfigManager,
                            DEFAULT_CONFIG, find_duplicates)


class ConfigTests(unittest.TestCase):
    def test_defaults_are_valid_and_not_hardcoded_ip(self):
        cfg, errors, warnings = validate_config(DEFAULT_CONFIG)
        self.assertEqual((errors, warnings), ([], []))
        self.assertEqual(cfg["atem"]["ip"], "")
        self.assertEqual(cfg["atem"]["me"], 2)

    def test_invalid_atem_ip_rejected(self):
        for bad in ("192.168.1", "abc", "999.1.1.1", "192.168.1.1.5"):
            _, errors, _ = validate_config({"atem": {"ip": bad}})
            self.assertTrue(errors, bad)

    def test_invalid_server_values_rejected(self):
        self.assertTrue(validate_config({"server": {"bind": "nope"}})[1])
        self.assertTrue(validate_config({"server": {"port": 80}})[1])
        self.assertTrue(validate_config({"atem": {"me": 5}})[1])
        self.assertEqual(validate_config({"atem": {"me": 4}})[1], [])
        self.assertTrue(validate_config({"observers": {"OBS1": {"input": 41}}})[1])
        self.assertEqual(validate_config({"observers": {"OBS1": {"input": 40}}})[1], [])

    def test_duplicate_mapping_warns_but_saves(self):
        cfg, errors, warnings = validate_config({"observers": {"OBS2": {"input": 1}}})
        self.assertEqual(errors, [])
        self.assertEqual(len(warnings), 1)
        self.assertEqual(find_duplicates(cfg["observers"]), {1: ["OBS1", "OBS2"]})

    def test_settings_survive_restart(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "config.json")
            m = ConfigManager(path)
            cfg = m.get()
            cfg["atem"]["ip"], cfg["atem"]["me"] = "192.168.10.240", 1
            cfg["observers"]["OBS4"]["input"] = 40
            cfg["observers"]["OBS4"]["camera_name"] = "CAM 4 - MAIN"
            self.assertEqual(m.update(cfg)[1], [])
            again = ConfigManager(path).get()
            self.assertEqual((again["atem"]["ip"], again["atem"]["me"], again["observers"]["OBS4"]["input"], again["observers"]["OBS4"]["camera_name"]),
                             ("192.168.10.240", 1, 40, "CAM 4 - MAIN"))

    def test_bad_save_is_refused_and_file_untouched(self):
        with tempfile.TemporaryDirectory() as d:
            m = ConfigManager(os.path.join(d, "config.json"))
            cfg = m.get(); cfg["atem"]["ip"] = "oops"
            self.assertIsNone(m.update(cfg)[0])
            self.assertEqual(m.get()["atem"]["ip"], "")

    def test_corrupt_file_is_backed_up(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "config.json")
            open(path, "w").write("{ not json")
            ConfigManager(path)
            self.assertTrue(os.path.exists(path + ".bad"))
            json.load(open(path))

    def test_observer_blank_controller_ip_allows_auto_discovery(self):
        cfg, errors = validate_observer({"observer_id": "OBS4", "server_ip": "", "server_port": 8765}, require_server=False)
        self.assertEqual(errors, [])
        self.assertEqual(cfg["server_ip"], "")

    def test_observer_settings(self):
        _, errors = validate_observer({"observer_id": "OBS9", "server_ip": "", "server_port": 5})
        self.assertEqual(len(errors), 3)
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "o.json")
            m = ObserverConfigManager(path)
            self.assertFalse(m.configured)
            cfg, errors = validate_observer({"observer_id": "obs3", "server_ip": "192.168.10.20", "server_port": "8765",
                                             "overlay_x": 40, "overlay_y": 60})
            self.assertEqual(errors, [])
            m.save(cfg)
            m2 = ObserverConfigManager(path)
            self.assertTrue(m2.configured)
            self.assertEqual((m2.cfg["observer_id"], m2.cfg["overlay_x"]), ("OBS3", 40))


if __name__ == "__main__":
    unittest.main()
