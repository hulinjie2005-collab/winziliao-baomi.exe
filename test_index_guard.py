import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import xiaohu_vault as v


class IndexGuardTests(unittest.TestCase):
    def test_missing_config_cannot_create_empty_vault_over_existing_index(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            with patch.object(v, "CONFIG_PATH", root/"config"), patch.object(v, "RECORDS_PATH", root/"index"):
                v.RECORDS_PATH.write_bytes(b"untouched")
                app = v.VaultApp.__new__(v.VaultApp)
                with self.assertRaises(ValueError):
                    app.load_config()
                self.assertEqual(v.RECORDS_PATH.read_bytes(), b"untouched")

    def test_corrupt_index_never_commits_a_blank_list(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"index"
            path.write_bytes(b"bad index")
            app = v.VaultApp.__new__(v.VaultApp)
            app.config = {"initialized": True}
            app.session = v.Session(b"m"*32, "主密码")
            with patch.object(v, "RECORDS_PATH", path), patch.object(v.messagebox,"showerror"):
                self.assertFalse(app.load_records())
                self.assertEqual(path.read_bytes(), b"bad index")
