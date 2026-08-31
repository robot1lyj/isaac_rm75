import os
import subprocess
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
ENTRY = ROOT / "scripts/run_rm75_vr_collection.sh"


class Rm75VrCollectionEntryTest(unittest.TestCase):
    def run_entry(self, *args):
        return subprocess.run(
            [str(ENTRY), *args],
            cwd=ROOT,
            env={**os.environ, "ACCEPT_EULA": ""},
            text=True,
            capture_output=True,
            check=False,
        )

    def test_help_is_available_without_runtime_dependencies(self):
        result = self.run_entry("--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("run_rm75_vr_collection.sh", result.stdout)
        self.assertIn("A 保存", result.stdout)

    def test_unknown_argument_is_rejected_before_startup(self):
        result = self.run_entry("--unexpected")
        self.assertEqual(result.returncode, 2)
        self.assertIn("不支持的参数", result.stderr)

    def test_invalid_tag_is_rejected_before_startup(self):
        result = self.run_entry("--tag", "bad/tag")
        self.assertEqual(result.returncode, 2)
        self.assertIn("tag 只能包含", result.stderr)


if __name__ == "__main__":
    unittest.main()
