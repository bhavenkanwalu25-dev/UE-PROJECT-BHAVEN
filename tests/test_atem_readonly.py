"""The ATEM module may read, never write. Fail loudly if someone adds a control call."""
import os, re, unittest

SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "atem_controller.py")


class ReadOnly(unittest.TestCase):
    def test_no_control_calls(self):
        text = open(SRC, encoding="utf-8").read()
        bad = re.findall(r"\.(set[A-Z]\w*|exec[A-Z]\w*|perform\w*|changeProgram\w*|changePreview\w*)\(", text)
        self.assertEqual(bad, [], "atem_controller.py must never send control commands")

    def test_me_selection_uses_zero_based_library_index(self):
        text = open(SRC, encoding="utf-8").read()
        self.assertIn("idx = self._me - 1", text)
        self.assertIn("self._me = 2", text)
        # PyATEMMax is installed on the target PC via requirements.txt; this
        # source-level check keeps the unit suite runnable without that package.
        self.assertIn("if a[\"me\"] not in (1, 2, 3, 4)",
                      open(os.path.join(os.path.dirname(SRC), "config_manager.py"), encoding="utf-8").read())


if __name__ == "__main__":
    unittest.main()
