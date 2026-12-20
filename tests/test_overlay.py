"""Draws the overlay off-screen and checks colours. Skipped if PySide6 isn't installed."""
import os, unittest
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
        o = Overlay(); o.set_status(state, connected)
        img = o.grab().toImage()
        return img.pixelColor(img.width() // 2, 4).name().upper(), img.pixelColor(img.width() // 2, 1).name().upper(), o

    def test_colours_and_border(self):
        inner, _, o = self.pixel("PROGRAM", True)
        self.assertEqual(inner, "#F0213F")
        self.assertEqual(self.pixel("PREVIEW", True)[0], "#0FB8CB")
        self.assertEqual(self.pixel("NOT_LIVE", True)[0], "#FFFFFF")
        self.assertEqual(self.pixel("ATEM_OFFLINE", True)[0], "#FF6FAE")

    def test_border_is_about_the_server_link(self):
        img = Overlay(); img.set_status("PROGRAM", True)
        c = img.grab().toImage().pixelColor(img.width() // 2, 2).name().upper()
        self.assertEqual(c, "#F5B700")                       # gold when connected
        img.set_status("PROGRAM", False)
        c = img.grab().toImage().pixelColor(img.width() // 2, 2).name().upper()
        self.assertEqual(c, "#B5BCC9")                       # grey when the controller link is down
        self.assertEqual(img.state, "CONNECTION_LOST")       # and never a stale PROGRAM

    def test_does_not_take_focus(self):
        from PySide6.QtCore import Qt
        o = Overlay()
        self.assertTrue(o.windowFlags() & Qt.WindowStaysOnTopHint)
        self.assertTrue(o.windowFlags() & Qt.WindowDoesNotAcceptFocus)
        self.assertTrue(o.testAttribute(Qt.WA_ShowWithoutActivating))


if __name__ == "__main__":
    unittest.main()
