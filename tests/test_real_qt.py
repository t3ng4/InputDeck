import os
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
HAS_QT = subprocess.run([sys.executable, "-c", "import PyQt6.QtWidgets"], capture_output=True).returncode == 0
REQUIRED = os.environ.get("INPUTDECK_REQUIRE_QT") == "1"


class RealWindow(unittest.TestCase):
    @unittest.skipUnless(HAS_QT or REQUIRED, "PyQt6 is not installed")
    def test_window_builds_and_draws(self):
        result = subprocess.run([sys.executable, str(HERE / "real_qt_check.py")], capture_output=True,
                                text=True, timeout=90)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
