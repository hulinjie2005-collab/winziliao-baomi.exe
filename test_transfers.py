"""Transfer integration tests; HVAULT_STRESS_MIB=64 enables the disk stress run."""
import collections
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest import mock
import zipfile

import xiaohu_vault as old

try:
    import vault_transfers as tx
except ModuleNotFoundError as error:
    if error.name != "vault_transfers":
        raise
    tx = None


class Pump:
    """Tk event-loop stand-in that rejects registration from the worker."""

    def __init__(self):
        self.callbacks = collections.deque()
        self.owner = threading.get_ident()

    def after(self, delay, fn):
        assert threading.get_ident() == self.owner
        self.callbacks.append(fn)


class Transfers(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(tx, "the transfer engine is not implemented")
        tmp = tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.addCleanup(old.configure_paths, old.ROOT_DIR)
        old.configure_paths(self.root / "app")
        self.dest = self.root / "out"
        self.app = old.VaultApp.__new__(old.VaultApp)
        self.app.root = Pump()
        self.app.session = old.Session(b"K" * 32, "password")
        self.app.records, self.app.history, self.app.checked_ids = [], [], set()
        self.app.selected_id = None
        self.owner = threading.get_ident()
        self.snapshots = []
        save = self.app.save_records

        def checked_save():
            self.assertEqual(threading.get_ident(), self.owner)
            save()
            self.snapshots.append([dict(rec) for rec in self.app.records])

        self.app.save_records = checked_save
        self.warn = self.enterContext(mock.patch.object(tx.messagebox, "showwarning"))
        self.enterContext(mock.patch.object(tx.messagebox, "showinfo"))
        self.view = self.enterContext(mock.patch.object(tx, "_Window")).return_value
        self.worker_ids = set()
        choose = old.choose_storage_bucket

        def bucket():
            self.worker_ids.add(threading.get_ident())
            return choose()

        self.enterContext(mock.patch.object(old, "choose_storage_bucket", bucket))

    def pump(self):
        end = time.monotonic() + 300
        while self.app._transfer_active:
            self.assertLess(time.monotonic(), end, "worker stalled")
            self.app.root.callbacks.popleft()()
            time.sleep(.001)
        self.assertNotIn(self.owner, self.worker_ids)

    def import_(self, *paths):
        self.assertTrue(tx.start_import(self.app, paths))
        self.pump()

    def export(self, *records):
        self.assertTrue(tx.start_export(self.app, records, self.dest))
        self.pump()

    def legacy(self, name, data, kind="file"):
        rid = f"legacy-{len(self.app.records)}"
        path = old.FILES_PATH / (rid + ".xhv")
        path.parent.mkdir(parents=True, exist_ok=True)
        box = old.encrypt_bytes(self.app.session.master_key, data, "file:" + rid)
        path.write_text(json.dumps(box), encoding="utf8")
        rec = dict(id=rid, name=name, size=len(data), kind=kind, stored_name=path.name)
        self.app.records.append(rec)
        return rec, path

    def test_round_trip_old_reader_new_writer_and_raw_video(self):
        for name, data in [("a.bin", os.urandom(256 * 1024 + 17)), ("clip.mp4", b"movie")]:
            source = self.root / name
            source.write_bytes(data)
            self.import_(source)
            self.assertFalse(source.exists())
            rec = self.app.records[0]
            if name.endswith(".mp4"):
                self.assertEqual(rec["storage"], "raw-video")
            before = self.root / "before"
            self.app.decrypt_record_to(rec, before)
            self.assertEqual(before.read_bytes(), data)
            self.export(rec)
            self.assertEqual((self.dest / name).read_bytes(), data)
            self.assertFalse(old.record_storage_path(rec).exists())
        self.assertEqual(self.app.records, [])
        self.warn.assert_not_called()

    def test_legacy_empty_and_partial_failure_and_collision(self):
        a, path = self.legacy("same.txt", b"bad")
        path.write_bytes(path.read_bytes().replace(b'"tag": "', b'"tag": "x'))
        b, _ = self.legacy("same.txt", b"")
        self.dest.mkdir()
        (self.dest / "same.txt").write_bytes(b"keep")
        self.export(a, b)
        self.assertEqual(self.app.records, [a])
        self.assertTrue(path.exists())
        self.assertEqual((self.dest / "same.txt").read_bytes(), b"keep")
        self.assertEqual((self.dest / "same (1).txt").read_bytes(), b"")
        self.assertEqual(len(list(self.dest.iterdir())), 2)
        self.warn.assert_called_once()

    def test_import_commit_failure_keeps_source_and_history(self):
        source = self.root / "source.mp4"
        source.write_bytes(b"original")
        self.app.save_records = mock.Mock(side_effect=OSError("index full"))
        self.import_(source)
        self.assertEqual(source.read_bytes(), b"original")
        self.assertEqual((self.app.records, self.app.history), ([], []))
        self.assertFalse(list(old.DATA_ROOT.rglob("*.xhraw")))
        self.warn.assert_called_once()

    def test_export_commit_failure_preserves_record_blob_and_completed_copy(self):
        rec, blob = self.legacy("data", b"contents")
        self.app.save_records = mock.Mock(side_effect=OSError("index full"))
        self.export(rec)
        self.assertEqual(self.app.records, [rec])
        self.assertTrue(blob.is_file())
        self.assertEqual(self.app.history, [])
        self.assertEqual((self.dest / "data").read_bytes(), b"contents")
        self.warn.assert_called_once()

    def test_folder_preserves_empty_dirs_and_does_not_merge(self):
        folder = self.root / "album"
        (folder / "empty").mkdir(parents=True)
        (folder / "content").write_bytes(b"data")
        self.import_(folder)
        self.assertFalse(folder.exists())
        rec = self.app.records[0]
        rec["name"] = "renamed"
        (self.dest / "renamed").mkdir(parents=True)
        self.export(rec)
        result = self.dest / "renamed (1)"
        self.assertEqual((result / "content").read_bytes(), b"data")
        self.assertTrue((result / "empty").is_dir())
        self.assertFalse(list((self.dest / "renamed").iterdir()))
        self.warn.assert_not_called()

    def test_unsafe_archive_members_never_publish(self):
        cases = ["../escape", "/escape", "C:/escape", "x/../escape",
                 "x/a:b", "x/CON.txt", "x/a.", "x\\escape"]
        for i, member in enumerate(cases):
            data = io.BytesIO()
            with zipfile.ZipFile(data, "w") as z:
                z.writestr("ok", b"data")
                z.writestr(member, b"unsafe")
            payload = data.getvalue()
            if member == "x\\escape":
                # ZipInfo normalizes backslashes when *writing* on Windows.
                payload = payload.replace(b"x/escape", b"x\\escape")
            self.legacy(f"bad{i}", payload, "folder")
        self.export(*self.app.records)
        self.assertEqual(len(self.app.records), len(cases))
        self.assertEqual(list(self.dest.iterdir()), [])
        self.assertFalse((self.root / "escape").exists())

    def test_changes_during_commit_not_deleted(self):
        folder = self.root / "changing"
        folder.mkdir()
        f = folder / "content"
        f.write_bytes(b"snapshot")
        saved_time = f.stat().st_mtime_ns
        save = self.app.save_records

        def modify():
            save()
            f.write_bytes(b"modified")
            os.utime(f, ns=(saved_time, saved_time))
            (folder / "new").write_bytes(b"new")

        self.app.save_records = modify
        self.import_(folder)
        self.assertEqual(f.read_bytes(), b"modified")
        self.assertTrue((folder / "new").exists())
        self.assertEqual(len(self.app.records), 1)
        self.warn.assert_called_once()

    def test_busy_entry_and_stale_export_record(self):
        rec, blob = self.legacy("first", b"payload")
        self.assertTrue(tx.start_export(self.app, [rec], self.dest))
        self.assertFalse(tx.start_import(self.app, [blob]))
        rec["name"] = "changed"
        self.pump()
        self.assertEqual(self.app.records, [rec])
        self.assertTrue(blob.exists())

    @unittest.skipUnless(os.getenv("HVAULT_STRESS_MIB"), "set HVAULT_STRESS_MIB to run")
    def test_disk_stress(self):
        mib = int(os.environ["HVAULT_STRESS_MIB"])
        block = os.urandom(1024 * 1024)
        for name, count in [("bulk.dat", mib), ("video.mp4", 4 * mib)]:
            src = self.root / name
            h = hashlib.sha256()
            with src.open("wb") as f:
                for _ in range(count):
                    f.write(block)
                    h.update(block)
                f.write(b"tail")
                h.update(b"tail")
            start = time.monotonic()
            with mock.patch.object(Path, "read_bytes", side_effect=AssertionError("unbounded read")), \
                 mock.patch.object(Path, "read_text", side_effect=AssertionError("unbounded read")):
                self.import_(src)
                self.export(*self.app.records)
            with (self.dest / name).open("rb") as f:
                self.assertEqual(hashlib.file_digest(f, "sha256").digest(), h.digest())
            print(f"{name}: {count} MiB round trip, SHA-256 OK, {time.monotonic()-start:.2f}s")
        self.warn.assert_not_called()


if __name__ == "__main__":
    unittest.main()
