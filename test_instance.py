import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from vault_instance import Instance


@unittest.skipUnless(os.name == "nt", "Windows instance signalling")
class InstanceTests(unittest.TestCase):
    def test_second_process_activates_only_matching_vault(self):
        with tempfile.TemporaryDirectory() as d:
            peer = Path(d) / "another"
            peer.mkdir()
            first = Instance(d)
            try:
                code = "from vault_instance import Instance; import sys; v=Instance(sys.argv[1]); print(v.primary); v.close()"
                def launch(path):
                    return subprocess.check_output([sys.executable, "-c", code, str(path)], text=True).strip()
                self.assertEqual(launch(peer), "True")
                self.assertFalse(first.activation_requested())
                self.assertEqual(launch(d), "False")
                self.assertTrue(first.activation_requested())
            finally:
                first.close()
            self.assertEqual(launch(d), "True")

    def test_lock_automatically_released_after_crash(self):
        with tempfile.TemporaryDirectory() as d:
            code = "from vault_instance import Instance; import os,sys; g=Instance(sys.argv[1]); os._exit(12 if g.primary else 1)"
            self.assertEqual(subprocess.run([sys.executable,"-c",code,d]).returncode,12)
            next_instance = Instance(d)
            try:
                self.assertTrue(next_instance.primary)
            finally:
                next_instance.close()
