import os
import subprocess
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
ENTRY = ROOT / "scripts/run_rm75_vr_to_mimic.sh"


class Rm75VrToMimicEntryTest(unittest.TestCase):
    def run_entry(self, *args):
        return subprocess.run(
            [str(ENTRY), *args],
            cwd=ROOT,
            env={**os.environ, "ACCEPT_EULA": ""},
            text=True,
            capture_output=True,
            check=False,
        )

    def test_help_is_available_without_isaac(self):
        result = self.run_entry("--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("source_kind=vr_teleop", result.stdout)
        self.assertIn("Mimic N", result.stdout)

    def test_count_below_ten_is_rejected_before_source_validation(self):
        result = self.run_entry(
            "--source", "outputs/missing.hdf5",
            "--manifest", "outputs/missing.json",
            "--count", "9",
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("大于等于 10", result.stderr)

    def test_unknown_argument_is_rejected(self):
        result = self.run_entry("--unknown")
        self.assertEqual(result.returncode, 2)
        self.assertIn("不支持的参数", result.stderr)


if __name__ == "__main__":
    unittest.main()
