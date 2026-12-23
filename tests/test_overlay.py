"""Draws the overlay off-screen and checks colours. Skipped if PySide6 isn't installed."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtWidgets import QApplication
    from observer_client import Overlay
    HAVE_QT = True
except ImportError:
    HAVE_QT = False


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class OverlayLook(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def pixel(self, state, connected):
        o = Overlay()
        o.set_status(state, connected)
        img = o.grab().toImage()
        return img.pixelColor(img.width() // 2, 10), o

    def assert_colour_close(self, actual, expected, tolerance=2):
        from PySide6.QtGui import QColor

        expected = QColor(expected)

        for channel in ("red", "green", "blue"):
            actual_value = getattr(actual, channel)()
            expected_value = getattr(expected, channel)()

            self.assertLessEqual(
                abs(actual_value - expected_value),
                tolerance,
                f"{channel} channel differs: "
                f"actual={actual_value}, expected={expected_value}"
            )

    def test_colours_and_transparency(self):
        expected = {
            "PROGRAM": "#F0213F",
            "PREVIEW": "#0FB8CB",
            "NOT_LIVE": "#FFFFFF",
            "ATEM_OFFLINE": "#FF6FAE",
        }

        for state, expected_color in expected.items():
            with self.subTest(state=state):
                color, _ = self.pixel(state, True)

                self.assert_colour_close(color, expected_color)
                self.assertEqual(color.alpha(), 128)

    def test_border_is_about_the_server_link(self):
        img = Overlay()
        img.set_status("PROGRAM", True)

        c = img.grab().toImage().pixelColor(
            img.width() // 2, 2
        ).name().upper()

        self.assertEqual(c, "#F5B700")

        img.set_status("PROGRAM", False)

        c = img.grab().toImage().pixelColor(
            img.width() // 2, 2
        ).name().upper()

        self.assertEqual(c, "#B5BCC9")
        self.assertEqual(img.state, "CONNECTION_LOST")

    def test_does_not_take_focus(self):
        from PySide6.QtCore import Qt

        o = Overlay()

        self.assertTrue(o.windowFlags() & Qt.WindowStaysOnTopHint)
        self.assertTrue(o.windowFlags() & Qt.WindowDoesNotAcceptFocus)
        self.assertTrue(o.testAttribute(Qt.WA_ShowWithoutActivating))


if __name__ == "__main__":
    unittest.main()
