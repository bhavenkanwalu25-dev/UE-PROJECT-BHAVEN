import unittest
import copy
from config_manager import validate_config, DEFAULT_CONFIG
from network_manager import TallyServer

class VmixMappingTests(unittest.TestCase):
    def test_only_mapped_vmix_input_can_tally(self):
        cfg = {**DEFAULT_CONFIG}
        cfg = copy.deepcopy(DEFAULT_CONFIG)
        cfg["source"] = "vmix"
        cfg["observers"]["OBS1"]["vmix_input"] = "deck-guid-1"
        cfg["observers"]["OBS2"]["vmix_input"] = "99"
        snap = {"online": True, "program": 2, "preview": 1,
                "inputs": [{"number":"1","key":"deck-guid-1","title":"DeckLink 1","type":"Video"},
                           {"number":"2","key":"gfx-guid","title":"Graphics","type":"Xaml"}]}
        result = TallyServer._vmix_tallies(cfg, snap)
        self.assertEqual(result["OBS1"]["state"], "PREVIEW")
        self.assertEqual(result["OBS2"]["state"], "NOT_LIVE")
    def test_vmix_config_defaults_and_validation(self):
        cfg = copy.deepcopy(DEFAULT_CONFIG)
        cfg["source"] = "vmix"
        cfg["vmix"] = {"ip":"192.168.1.100","port":8088,"output":"Output 1"}
        cfg["observers"]["OBS1"]["vmix_input"] = "1"
        clean, errors, _ = validate_config(cfg)
        self.assertFalse(errors)
        self.assertEqual(clean["vmix"]["port"],8088)
