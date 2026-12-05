import tempfile
import unittest
import io
from pathlib import Path
from unittest import mock

from PIL import Image

import xiaohu_vault as vault


def capture_paths():
    return (
        vault.ROOT_DIR,
        vault.DATA_ROOT,
        vault.VAULT_DIR,
        vault.FILES_PATH,
        vault.TEMP_PATH,
        vault.CONFIG_PATH,
        vault.RECORDS_PATH,
    )


def restore_paths(values):
    (
        vault.ROOT_DIR,
        vault.DATA_ROOT,
        vault.VAULT_DIR,
        vault.FILES_PATH,
        vault.TEMP_PATH,
        vault.CONFIG_PATH,
        vault.RECORDS_PATH,
    ) = values


class FastVideoTests(unittest.TestCase):
    def test_open_dispatches_preparation_off_ui_thread(self):
        app = object.__new__(vault.VaultApp)
        app._open_in_progress = False
        app._open_results = vault.queue.Queue()
        app.root = mock.Mock()
        app.prepare_record_for_open = mock.Mock(return_value=Path("video.m3u8"))
        rec = {"id": "video", "name": "video.m3u8"}
        with mock.patch.object(vault.threading, "Thread") as thread:
            app.start_open_record(rec, False)
        self.assertTrue(app._open_in_progress)
        app.prepare_record_for_open.assert_not_called()
        thread.return_value.start.assert_called_once()

    def test_lock_is_refused_while_file_is_opening(self):
        app = object.__new__(vault.VaultApp)
        app._open_in_progress = True
        app.cleanup_temp = mock.Mock()
        with mock.patch.object(vault.messagebox, "showwarning"):
            self.assertFalse(app.lock_now())
        app.cleanup_temp.assert_not_called()

    def test_fast_video_open_does_not_copy_when_hardlink_fails(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            old_values = capture_paths()
            vault.configure_paths(root)
            vault.FILES_PATH.mkdir(parents=True)
            try:
                stored = vault.FILES_PATH / "abc.xhraw"
                stored.write_bytes(b"video")
                app = object.__new__(vault.VaultApp)
                rec = {
                    "id": "abc",
                    "name": "movie.mp4",
                    "storage": "raw-video",
                    "stored_name": "abc.xhraw",
                }
                target = root / "movie.mp4"
                with mock.patch("xiaohu_vault.os.link", side_effect=OSError("no hardlink")):
                    with mock.patch("xiaohu_vault.shutil.copy2") as copy2:
                        with self.assertRaises(RuntimeError):
                            app.materialize_record_for_open(rec, target)
                        copy2.assert_not_called()
            finally:
                restore_paths(old_values)


class ObfuscatedDataLayoutTests(unittest.TestCase):
    def test_data_folder_name_is_obfuscated(self):
        self.assertNotIn("小胡", vault.DATA_DIR_NAME)
        self.assertNotIn("保险柜", vault.DATA_DIR_NAME)
        self.assertRegex(vault.DATA_DIR_NAME, r"^[A-Za-z0-9]{12,}$")

    def test_legacy_chinese_data_folder_migrates_to_obfuscated_layout(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            old_values = capture_paths()
            try:
                vault.configure_paths(root)
                legacy = root / vault.OLD_DATA_DIR_NAME
                legacy.mkdir()
                (legacy / "vault.json").write_text("legacy", encoding="utf-8")
                (legacy / "files").mkdir()

                app = object.__new__(vault.VaultApp)
                app.ensure_dirs()

                self.assertFalse(legacy.exists())
                self.assertTrue(vault.DATA_ROOT.exists())
                self.assertTrue(vault.CONFIG_PATH.exists())
                self.assertEqual(vault.CONFIG_PATH.read_text(encoding="utf-8"), "legacy")
                self.assertGreaterEqual(len([p for p in vault.DATA_ROOT.iterdir() if p.is_dir()]), 20)
            finally:
                restore_paths(old_values)


class StorageLayoutV2Tests(unittest.TestCase):
    def test_completed_layout_marker_skips_full_decoy_rescan(self):
        with tempfile.TemporaryDirectory() as td:
            old_values = capture_paths()
            try:
                vault.configure_paths(Path(td))
                vault.DATA_ROOT.mkdir()
                (vault.DATA_ROOT / ".layout_v2").write_text("20x20", encoding="ascii")
                with mock.patch.object(vault, "write_small_decoy_file") as writer:
                    vault.ensure_decoy_layout()
                writer.assert_not_called()
                self.assertTrue(vault.VAULT_DIR.exists())
            finally:
                restore_paths(old_values)

    def test_layout_has_20_by_20_buckets_with_zero_byte_decoys(self):
        with tempfile.TemporaryDirectory() as td:
            old_values = capture_paths()
            try:
                vault.configure_paths(Path(td))
                buckets = vault.storage_bucket_dirs()
                vault.ensure_decoy_layout()

                self.assertEqual(len(buckets), 400)
                self.assertEqual(len({bucket.parent for bucket in buckets}), 20)
                for bucket in buckets:
                    self.assertTrue(bucket.is_dir())
                    zero_byte_files = [
                        item
                        for item in bucket.iterdir()
                        if item.is_file() and item.stat().st_size == 0
                    ]
                    self.assertIn(len(zero_byte_files), (5, 6))
            finally:
                restore_paths(old_values)

    def test_storage_bucket_is_outside_legacy_files_directory(self):
        with tempfile.TemporaryDirectory() as td:
            old_values = capture_paths()
            try:
                vault.configure_paths(Path(td))
                vault.ensure_decoy_layout()

                bucket = vault.choose_storage_bucket()

                self.assertIn(bucket, vault.storage_bucket_dirs())
                self.assertNotEqual(bucket, vault.FILES_PATH)
                self.assertNotIn(vault.FILES_PATH, bucket.parents)
            finally:
                restore_paths(old_values)

    def test_record_location_is_rediscovered_after_manual_internal_move(self):
        with tempfile.TemporaryDirectory() as td:
            old_values = capture_paths()
            try:
                vault.configure_paths(Path(td))
                vault.ensure_decoy_layout()
                first, second = vault.storage_bucket_dirs()[:2]
                stored_name = "abc123.xhv"
                original = first / stored_name
                moved = second / stored_name
                original.write_bytes(b"encrypted")
                rec = {"stored_name": stored_name}
                vault.set_record_storage_path(rec, original)
                original.replace(moved)

                resolved = vault.record_storage_path(rec)

                self.assertEqual(resolved, moved)
                self.assertEqual(rec["stored_relpath"], moved.relative_to(vault.DATA_ROOT).as_posix())
            finally:
                restore_paths(old_values)


class RecordPresentationTests(unittest.TestCase):
    def test_record_categories_match_visible_filters(self):
        cases = {
            "report.docx": "文档",
            "photo.png": "图片",
            "iphone.heif": "图片",
            "clip.mp4": "视频",
            "song.mp3": "音频",
            "archive.zip": "压缩包",
            "script.py": "其他",
            "camera.mts": "视频",
            "old-film.rmvb": "视频",
            "stream.m2v": "视频",
            "camera.hevc": "视频",
            "raw.h264": "视频",
            "clip.264": "视频",
            "frames.y4m": "视频",
        }
        for name, expected in cases.items():
            with self.subTest(name=name):
                self.assertEqual(vault.record_category({"name": name, "kind": "file"}), expected)

    def test_filter_hides_deleted_records_except_in_recycle_bin(self):
        records = [
            {"id": "1", "name": "report.docx", "kind": "file", "deleted": False},
            {"id": "2", "name": "photo.png", "kind": "file", "deleted": True},
            {"id": "3", "name": "clip.mp4", "kind": "file"},
        ]

        self.assertEqual([item["id"] for item in vault.filter_records(records, "全部文件")], ["1", "3"])
        self.assertEqual([item["id"] for item in vault.filter_records(records, "文档")], ["1"])
        self.assertEqual([item["id"] for item in vault.filter_records(records, "回收站")], ["2"])

    def test_file_sizes_are_human_readable(self):
        cases = ((None, "-"), (0, "0 B"), (512, "512 B"), (1024, "1.0 KB"), (1024 * 1024, "1.0 MB"))
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(vault.format_size(value), expected)


class OneTimeKeyDisplayTests(unittest.TestCase):
    def test_master_password_session_can_recover_valid_display_key(self):
        master_key = b"m" * 32
        code = "AB12CD34EF56GH78JK90"
        app = object.__new__(vault.VaultApp)
        app.session = vault.Session(master_key, "主密码")
        app.config = {
            "one_time": {
                "valid": True,
                "display": vault.encrypt_bytes(master_key, code.encode("ascii"), "one-time-display"),
            }
        }

        self.assertEqual(app.current_one_time_key(), code)

    def test_invalid_or_legacy_key_is_not_displayed(self):
        app = object.__new__(vault.VaultApp)
        app.session = vault.Session(b"m" * 32, "主密码")
        app.config = {"one_time": {"valid": False}}

        self.assertIsNone(app.current_one_time_key())
class InternalMoveTests(unittest.TestCase):
    def test_managed_move_preserves_bytes_and_updates_record_path(self):
        with tempfile.TemporaryDirectory() as td:
            old_values = capture_paths()
            try:
                vault.configure_paths(Path(td))
                vault.ensure_decoy_layout()
                source = vault.storage_bucket_dirs()[0] / "move-me.xhv"
                source.write_bytes(b"locked-data")
                rec = {"id": "move-me", "stored_name": source.name}
                vault.set_record_storage_path(rec, source)
                app = object.__new__(vault.VaultApp)

                target = app.move_record_internal(rec)

                self.assertFalse(source.exists())
                self.assertTrue(target.exists())
                self.assertEqual(target.read_bytes(), b"locked-data")
                self.assertEqual(rec["stored_relpath"], target.relative_to(vault.DATA_ROOT).as_posix())
                self.assertNotEqual(source.parent, target.parent)
            finally:
                restore_paths(old_values)

    def test_scattered_raw_video_uses_hardlink_entry(self):
        with tempfile.TemporaryDirectory() as td:
            old_values = capture_paths()
            try:
                root = Path(td)
                vault.configure_paths(root)
                vault.ensure_decoy_layout()
                source = vault.storage_bucket_dirs()[10] / "video-id.xhraw"
                source.write_bytes(b"video-content")
                rec = {
                    "id": "video-id",
                    "name": "movie.mp4",
                    "storage": "raw-video",
                    "stored_name": source.name,
                }
                vault.set_record_storage_path(rec, source)
                target = root / "movie.mp4"
                app = object.__new__(vault.VaultApp)

                app.materialize_record_for_open(rec, target)

                self.assertTrue(target.exists())
                self.assertTrue(Path(source).samefile(target))
            finally:
                restore_paths(old_values)
class ImportPathTests(unittest.TestCase):
    def test_import_paths_moves_file_and_records_size_in_random_bucket(self):
        with tempfile.TemporaryDirectory() as td:
            old_values = capture_paths()
            try:
                root = Path(td)
                vault.configure_paths(root)
                app = object.__new__(vault.VaultApp)
                app.session = vault.Session(b"k" * 32, "主密码")
                app.records = []
                app.ensure_dirs()
                source = root / "notes.txt"
                source.write_bytes(b"hello")

                imported = app.import_paths([source], notify=False)

                self.assertEqual(imported, 1)
                self.assertFalse(source.exists())
                self.assertEqual(len(app.records), 1)
                self.assertEqual(app.records[0]["size"], 5)
                stored = vault.record_storage_path(app.records[0])
                self.assertTrue(stored.exists())
                self.assertIn(stored.parent, vault.storage_bucket_dirs())
            finally:
                restore_paths(old_values)


class CheckedSelectionTests(unittest.TestCase):
    def test_checked_records_take_priority_over_focused_record(self):
        records = [
            {"id": "one", "name": "one.txt"},
            {"id": "two", "name": "two.txt"},
            {"id": "three", "name": "three.txt"},
        ]

        selected = vault.resolve_action_records(records, {"one", "three"}, "two")

        self.assertEqual([rec["id"] for rec in selected], ["one", "three"])

    def test_focused_record_is_used_when_nothing_is_checked(self):
        records = [
            {"id": "one", "name": "one.txt"},
            {"id": "two", "name": "two.txt"},
        ]

        selected = vault.resolve_action_records(records, set(), "two")

        self.assertEqual([rec["id"] for rec in selected], ["two"])


class ThumbnailSourceTests(unittest.TestCase):
    def test_thumbnail_refresh_updates_only_changed_list_row(self):
        app = object.__new__(vault.VaultApp)
        app._thumbnail_refresh_scheduled = True
        app._thumbnail_changed_ids = {"one"}
        app.session = vault.Session(b"t" * 32, "主密码")
        app.current_category = "视频"
        app.view_mode = "列表"
        app.file_view_host = mock.Mock()
        app.file_tree = mock.Mock()
        app.checked_ids = set()
        app.selected_id = None
        app._tree_images = {}
        app.visible_records = mock.Mock(return_value=[{"id": "one"}, {"id": "two"}])
        app.list_lead_photo = mock.Mock(return_value="photo")
        app.refresh_list = mock.Mock()
        app.refresh_thumbnail_view()
        app.file_tree.item.assert_called_once_with("one", image="photo")
        app.refresh_list.assert_not_called()

    def test_many_video_thumbnails_are_queued_without_starting_one_thread_each(self):
        app = object.__new__(vault.VaultApp)
        app.session = vault.Session(b"t" * 32, "主密码")
        app._thumbnail_jobs = set()
        app._thumbnail_epoch = 4
        app._thumbnail_pending = vault.queue.Queue()
        app.materialize_thumbnail_source = mock.Mock(return_value=Path("sample.mp4"))
        with mock.patch.object(vault.threading, "Thread") as thread:
            for index in range(150):
                app.schedule_video_thumbnail({"id": str(index)}, 34)
        self.assertEqual(app._thumbnail_pending.qsize(), 150)
        thread.assert_not_called()

    def test_old_thumbnail_result_does_not_clear_new_session_job(self):
        app = object.__new__(vault.VaultApp)
        app._thumbnail_results = vault.queue.Queue()
        app._thumbnail_results.put((1, ("video", 34), None))
        app._thumbnail_jobs = {("video", 34)}
        app._thumbnail_epoch = 2
        app.root = mock.Mock()
        app.poll_thumbnail_results()
        self.assertEqual(app._thumbnail_jobs, {("video", 34)})

    def test_video_thumbnail_source_is_a_hardlink_with_original_extension(self):
        with tempfile.TemporaryDirectory() as td:
            old_values = capture_paths()
            try:
                root = Path(td)
                vault.configure_paths(root)
                vault.ensure_decoy_layout()
                source = vault.storage_bucket_dirs()[0] / "video-id.xhraw"
                source.write_bytes(b"video-content")
                rec = {
                    "id": "video-id",
                    "name": "holiday.mkv",
                    "storage": "raw-video",
                    "stored_name": source.name,
                }
                vault.set_record_storage_path(rec, source)
                app = object.__new__(vault.VaultApp)

                preview = app.materialize_thumbnail_source(rec)

                self.assertEqual(preview.suffix.lower(), ".mkv")
                self.assertTrue(preview.samefile(source))
            finally:
                restore_paths(old_values)


class ScrollPositionTests(unittest.TestCase):
    def test_scroll_position_is_kept_separately_for_each_category_and_view(self):
        app = object.__new__(vault.VaultApp)
        app.scroll_positions = {}
        app.current_category = "视频"
        app.view_mode = "大图标"

        app.remember_scroll_position(0.63)
        app.current_category = "图片"
        app.view_mode = "列表"
        app.remember_scroll_position(0.21)

        app.current_category = "视频"
        app.view_mode = "大图标"
        self.assertEqual(app.saved_scroll_position(), 0.63)
        app.current_category = "图片"
        app.view_mode = "列表"
        self.assertEqual(app.saved_scroll_position(), 0.21)


class BatchActionTests(unittest.TestCase):
    def test_multiple_records_move_to_recycle_bin_and_restore_together(self):
        records = [
            {"id": "one", "name": "one.txt", "deleted": False},
            {"id": "two", "name": "two.txt", "deleted": False},
        ]
        app = object.__new__(vault.VaultApp)

        app.move_records_to_recycle_bin(records)
        self.assertTrue(all(rec["deleted"] for rec in records))
        self.assertTrue(all(rec.get("deleted_at") for rec in records))

        app.restore_records(records)
        self.assertTrue(all(not rec["deleted"] for rec in records))
        self.assertTrue(all("deleted_at" not in rec for rec in records))

    def test_multiple_encrypted_files_export_to_one_folder(self):
        with tempfile.TemporaryDirectory() as td:
            old_values = capture_paths()
            try:
                root = Path(td)
                vault.configure_paths(root)
                vault.ensure_decoy_layout()
                vault.TEMP_PATH.mkdir(parents=True, exist_ok=True)
                destination = root / "exported"
                destination.mkdir()
                master_key = b"z" * 32
                records = []
                for index, (name, content) in enumerate((("one.txt", b"one"), ("two.txt", b"two"))):
                    record_id = f"id-{index}"
                    stored = vault.storage_bucket_dirs()[index] / f"{record_id}.xhv"
                    box = vault.encrypt_bytes(master_key, content, f"file:{record_id}")
                    stored.write_text(vault.json.dumps(box), encoding="utf-8")
                    rec = {"id": record_id, "name": name, "kind": "file", "stored_name": stored.name, "exported": False}
                    vault.set_record_storage_path(rec, stored)
                    records.append(rec)
                app = object.__new__(vault.VaultApp)
                app.session = vault.Session(master_key, "主密码")

                exported = app.export_records_to(records, destination)

                self.assertEqual(exported, 2)
                self.assertEqual((destination / "one.txt").read_bytes(), b"one")
                self.assertEqual((destination / "two.txt").read_bytes(), b"two")
                self.assertEqual(app.records, [])
                self.assertTrue(all(not vault.record_storage_path(rec).exists() for rec in records))
            finally:
                restore_paths(old_values)

    def test_folder_export_does_not_overwrite_existing_folder(self):
        with tempfile.TemporaryDirectory() as td:
            old_values = capture_paths()
            try:
                root = Path(td)
                vault.configure_paths(root)
                vault.ensure_decoy_layout()
                vault.TEMP_PATH.mkdir(parents=True, exist_ok=True)
                master_key = b"f" * 32
                archive_bytes = io.BytesIO()
                with vault.zipfile.ZipFile(archive_bytes, "w") as archive:
                    archive.writestr("资料夹/note.txt", b"new")
                rec = {"id": "folder-id", "name": "资料夹", "kind": "folder", "stored_name": "folder-id.xhv"}
                stored = vault.storage_bucket_dirs()[0] / rec["stored_name"]
                stored.write_text(vault.json.dumps(vault.encrypt_bytes(master_key, archive_bytes.getvalue(), "file:folder-id")), encoding="utf-8")
                vault.set_record_storage_path(rec, stored)
                destination = root / "exported"
                (destination / "资料夹").mkdir(parents=True)
                (destination / "资料夹" / "note.txt").write_bytes(b"old")
                app = object.__new__(vault.VaultApp)
                app.session = vault.Session(master_key, "主密码")

                app.export_records_to([rec], destination)

                self.assertEqual((destination / "资料夹" / "note.txt").read_bytes(), b"old")
                self.assertEqual((destination / "资料夹 (1)" / "note.txt").read_bytes(), b"new")
            finally:
                restore_paths(old_values)

    def test_permanent_delete_rolls_back_when_staging_one_file_fails(self):
        with tempfile.TemporaryDirectory() as td:
            old_values = capture_paths()
            try:
                root = Path(td)
                vault.configure_paths(root)
                vault.ensure_decoy_layout()
                vault.TEMP_PATH.mkdir(parents=True, exist_ok=True)
                records = []
                for index in range(2):
                    stored = vault.storage_bucket_dirs()[index] / f"delete-{index}.xhv"
                    stored.write_bytes(f"data-{index}".encode())
                    rec = {"id": f"delete-{index}", "name": f"delete-{index}.txt", "stored_name": stored.name}
                    vault.set_record_storage_path(rec, stored)
                    records.append(rec)
                app = object.__new__(vault.VaultApp)
                app.records = list(records)
                original_replace = Path.replace

                def flaky_replace(path, target):
                    if path.name == "delete-1.xhv":
                        raise OSError("disk error")
                    return original_replace(path, target)

                with mock.patch.object(Path, "replace", autospec=True, side_effect=flaky_replace):
                    with self.assertRaises(OSError):
                        app.permanently_delete_records(records)

                self.assertEqual([rec["id"] for rec in app.records], ["delete-0", "delete-1"])
                self.assertTrue(all(vault.record_storage_path(rec).exists() for rec in records))
            finally:
                restore_paths(old_values)

    def test_permanent_delete_removes_open_and_thumbnail_entries(self):
        with tempfile.TemporaryDirectory() as td:
            old_values = capture_paths()
            try:
                root = Path(td)
                vault.configure_paths(root)
                vault.ensure_decoy_layout()
                vault.TEMP_PATH.mkdir(parents=True, exist_ok=True)
                stored = vault.storage_bucket_dirs()[0] / "video.xhraw"
                stored.write_bytes(b"video")
                rec = {"id": "video", "name": "video.mp4", "storage": "raw-video", "stored_name": stored.name}
                vault.set_record_storage_path(rec, stored)
                open_dir = vault.TEMP_PATH / rec["id"]
                thumb_dir = vault.TEMP_PATH / "thumbnails" / rec["id"]
                open_dir.mkdir(parents=True)
                thumb_dir.mkdir(parents=True)
                (open_dir / rec["name"]).write_bytes(b"plain")
                (thumb_dir / rec["name"]).write_bytes(b"plain")
                app = object.__new__(vault.VaultApp)
                app.records = [rec]

                app.permanently_delete_records([rec])

                self.assertFalse(open_dir.exists())
                self.assertFalse(thumb_dir.exists())
                self.assertFalse(stored.exists())
            finally:
                restore_paths(old_values)

    def test_post_commit_cleanup_failure_becomes_pending_delete_not_rollback(self):
        with tempfile.TemporaryDirectory() as td:
            old_values = capture_paths()
            try:
                root = Path(td)
                vault.configure_paths(root)
                vault.ensure_decoy_layout()
                vault.TEMP_PATH.mkdir(parents=True, exist_ok=True)
                stored = vault.storage_bucket_dirs()[0] / "pending.xhv"
                stored.write_bytes(b"locked")
                rec = {"id": "pending", "name": "pending.txt", "stored_name": stored.name}
                vault.set_record_storage_path(rec, stored)
                app = object.__new__(vault.VaultApp)
                app.records = [rec]
                app.session = None
                original_unlink = Path.unlink

                def fail_staging_unlink(path, *args, **kwargs):
                    if "delete_staging" in path.parts and path.name == "pending.xhv":
                        raise OSError("busy")
                    return original_unlink(path, *args, **kwargs)

                with mock.patch.object(Path, "unlink", autospec=True, side_effect=fail_staging_unlink):
                    pending = app.permanently_delete_records([rec])

                self.assertEqual(pending, 1)
                self.assertEqual(app.records, [])
                self.assertFalse(stored.exists())
                self.assertTrue(any((vault.VAULT_DIR / "delete_staging").rglob("pending.xhv")))
                app.cleanup_delete_staging()
                self.assertFalse((vault.VAULT_DIR / "delete_staging").exists())
            finally:
                restore_paths(old_values)


class ContextSelectionTests(unittest.TestCase):
    def test_right_clicking_unchecked_record_replaces_old_checked_selection(self):
        app = object.__new__(vault.VaultApp)
        app.checked_ids = {"old-one", "old-two"}
        app.selected_id = "old-one"

        app.prepare_context_selection("clicked")

        self.assertEqual(app.selected_id, "clicked")
        self.assertEqual(app.checked_ids, {"clicked"})

    def test_right_clicking_checked_record_preserves_batch_selection(self):
        app = object.__new__(vault.VaultApp)
        app.checked_ids = {"one", "two"}
        app.selected_id = "one"

        app.prepare_context_selection("two")

        self.assertEqual(app.selected_id, "two")
        self.assertEqual(app.checked_ids, {"one", "two"})


class ImportRollbackTests(unittest.TestCase):
    def test_atomic_text_write_replaces_complete_file(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "records.xhlog"
            target.write_text("old", encoding="utf-8")

            vault.atomic_write_text(target, "new")

            self.assertEqual(target.read_text(encoding="utf-8"), "new")
            self.assertEqual([item.name for item in target.parent.iterdir()], ["records.xhlog"])

    def test_video_source_is_preserved_when_record_save_fails(self):
        with tempfile.TemporaryDirectory() as td:
            old_values = capture_paths()
            try:
                root = Path(td)
                vault.configure_paths(root)
                app = object.__new__(vault.VaultApp)
                app.session = vault.Session(b"r" * 32, "主密码")
                app.records = []
                app.ensure_dirs()
                source = root / "movie.mp4"
                source.write_bytes(b"video")
                app.save_records = mock.Mock(side_effect=OSError("disk full"))

                with self.assertRaises(OSError):
                    app.store_raw_video_into_vault(source)

                self.assertTrue(source.exists())
                self.assertEqual(app.records, [])
                self.assertEqual(list(vault.DATA_ROOT.rglob("*.xhraw")), [])
            finally:
                restore_paths(old_values)


class ThemePreferenceTests(unittest.TestCase):
    def test_silver_mark_scales_without_a_background_tile(self):
        for size in (32, 180):
            mark = vault.vault_emblem(size, "dark")
            self.assertEqual(mark.size, (size, size))
            self.assertEqual(mark.getpixel((0, 0))[3], 0)
            r, g, b, alpha = mark.getpixel((size // 2, size // 2))
            self.assertGreater(g, r)
            self.assertGreater(alpha, 200)

    def test_cover_click_does_not_toggle_batch_selection(self):
        app = vault.VaultApp.__new__(vault.VaultApp)
        app.file_tree = mock.Mock()
        app.file_tree.identify_region.return_value = "tree"
        app.file_tree.identify_row.return_value = "a"
        app.file_tree.bbox.return_value = (0, 20, 106, 50)
        app.file_tree.identify_element.side_effect = lambda x, y: "image" if x >= 18 else "indicator"
        app.toggle_checked = mock.Mock()
        app.on_tree_click(mock.Mock(x=61, y=45))
        app.toggle_checked.assert_not_called()
        self.assertEqual(app.on_tree_click(mock.Mock(x=42, y=45)), "break")
        app.toggle_checked.assert_called_once_with("a")

    def test_theme_name_accepts_only_light_or_dark(self):
        self.assertEqual(vault.normalize_theme("dark"), "dark")
        self.assertEqual(vault.normalize_theme("light"), "light")
        self.assertEqual(vault.normalize_theme("unexpected"), "light")
        self.assertEqual(vault.normalize_theme(None), "light")

    def test_dark_theme_defines_readable_hover_and_danger_surfaces(self):
        palette = vault.THEMES["dark"]
        self.assertEqual(palette["NEUTRAL_HOVER"], "#2C3835")
        self.assertEqual(palette["ACCENT_HOVER"], "#30514C")
        self.assertEqual(palette["DANGER_SOFT"], "#3A2529")
        self.assertEqual(palette["DANGER_HOVER"], "#4A2C31")

    def test_history_filter_supports_all_and_specific_actions(self):
        entries = [
            {"action": "导入", "file_name": "a.txt"},
            {"action": "导出", "file_name": "b.txt"},
        ]
        self.assertEqual(vault.filter_history(entries, "全部"), entries)
        self.assertEqual(vault.filter_history(entries, "导出"), [entries[1]])

    def test_history_sidebar_label_does_not_require_a_file_count(self):
        self.assertEqual(vault.category_button_text("历史记录", {"全部文件": 2}), "历史记录")


class EncryptedHistoryTests(unittest.TestCase):
    def test_history_is_saved_inside_encrypted_records_payload(self):
        with tempfile.TemporaryDirectory() as td:
            old_values = capture_paths()
            try:
                vault.configure_paths(Path(td))
                vault.VAULT_DIR.mkdir(parents=True)
                app = object.__new__(vault.VaultApp)
                app.session = vault.Session(b"h" * 32, "主密码")
                app.records = []
                app.history = []

                app.add_history("导入", "秘密文件.txt", "成功")

                ciphertext = vault.RECORDS_PATH.read_text(encoding="utf-8")
                self.assertNotIn("秘密文件", ciphertext)
                restored = object.__new__(vault.VaultApp)
                restored.session = app.session
                restored.records = []
                restored.history = []
                restored.load_records()
                self.assertEqual(restored.history[0]["action"], "导入")
                self.assertEqual(restored.history[0]["file_name"], "秘密文件.txt")
                self.assertEqual(restored.history[0]["result"], "成功")
            finally:
                restore_paths(old_values)

    def test_failed_lock_does_not_record_successful_lock_event(self):
        app = object.__new__(vault.VaultApp)
        app.session = vault.Session(b"l" * 32, "主密码")
        app.add_history = mock.Mock()
        app.save_records = mock.Mock()
        app.cleanup_temp = mock.Mock(side_effect=RuntimeError("busy"))
        with mock.patch.object(vault.messagebox, "showerror"):
            self.assertFalse(app.lock_now())
        app.add_history.assert_not_called()


class RenameRecordTests(unittest.TestCase):
    def test_rename_changes_only_stem_and_preserves_extension(self):
        app = object.__new__(vault.VaultApp)
        app.records = [{"id": "one", "name": "old.mp4"}]
        app.history = []
        app.session = None

        result = app.rename_record(app.records[0], "旅行记录")

        self.assertEqual(result, "旅行记录.mp4")
        self.assertEqual(app.records[0]["name"], "旅行记录.mp4")

    def test_rename_rejects_invalid_or_duplicate_name(self):
        app = object.__new__(vault.VaultApp)
        app.records = [
            {"id": "one", "name": "old.txt"},
            {"id": "two", "name": "taken.txt"},
        ]
        app.history = []
        app.session = None

        for invalid in ("", "   ", "bad/name", "taken"):
            with self.subTest(name=invalid):
                with self.assertRaises(ValueError):
                    app.rename_record(app.records[0], invalid)


class ExportRemovesFromVaultTests(unittest.TestCase):
    def test_successful_export_removes_record_and_stored_payload(self):
        with tempfile.TemporaryDirectory() as td:
            old_values = capture_paths()
            try:
                root = Path(td)
                vault.configure_paths(root)
                vault.ensure_decoy_layout()
                vault.TEMP_PATH.mkdir(parents=True, exist_ok=True)
                destination = root / "exported"
                destination.mkdir()
                master_key = b"x" * 32
                record_id = "export-one"
                stored = vault.storage_bucket_dirs()[0] / f"{record_id}.xhv"
                stored.write_text(
                    vault.json.dumps(vault.encrypt_bytes(master_key, b"content", f"file:{record_id}")),
                    encoding="utf-8",
                )
                rec = {"id": record_id, "name": "note.txt", "kind": "file", "stored_name": stored.name}
                vault.set_record_storage_path(rec, stored)
                app = object.__new__(vault.VaultApp)
                app.session = vault.Session(master_key, "主密码")
                app.records = [rec]
                app.history = []

                exported = app.export_records_to([rec], destination)

                self.assertEqual(exported, 1)
                self.assertEqual((destination / "note.txt").read_bytes(), b"content")
                self.assertEqual(app.records, [])
                self.assertFalse(stored.exists())
            finally:
                restore_paths(old_values)

    def test_encrypted_file_record_and_payload_roll_back_when_save_fails(self):
        with tempfile.TemporaryDirectory() as td:
            old_values = capture_paths()
            try:
                root = Path(td)
                vault.configure_paths(root)
                app = object.__new__(vault.VaultApp)
                app.session = vault.Session(b"e" * 32, "主密码")
                app.records = []
                app.ensure_dirs()
                source = root / "report.txt"
                source.write_bytes(b"report")
                app.save_records = mock.Mock(side_effect=OSError("disk full"))

                with self.assertRaises(OSError):
                    app.encrypt_file_into_vault(source, source.name, "TXT", "file")

                self.assertTrue(source.exists())
                self.assertEqual(app.records, [])
                self.assertEqual(list(vault.DATA_ROOT.rglob("*.xhv")), [])
            finally:
                restore_paths(old_values)


class TempCleanupTests(unittest.TestCase):
    def test_strict_cleanup_reports_files_that_cannot_be_removed(self):
        with tempfile.TemporaryDirectory() as td:
            old_values = capture_paths()
            try:
                vault.configure_paths(Path(td))
                vault.TEMP_PATH.mkdir(parents=True)
                locked = vault.TEMP_PATH / "locked"
                locked.mkdir()
                (locked / "open.mp4").write_bytes(b"video")
                app = object.__new__(vault.VaultApp)

                with mock.patch("xiaohu_vault.shutil.rmtree", side_effect=OSError("in use")):
                    with self.assertRaisesRegex(RuntimeError, "临时文件"):
                        app.cleanup_temp(strict=True)
            finally:
                restore_paths(old_values)


class RealThumbnailTests(unittest.TestCase):
    def test_encrypted_image_preview_uses_original_pixels(self):
        with tempfile.TemporaryDirectory() as td:
            old_values = capture_paths()
            try:
                root = Path(td)
                vault.configure_paths(root)
                vault.ensure_decoy_layout()
                master_key = b"p" * 32
                source = Image.new("RGB", (80, 40), (220, 30, 40))
                payload = io.BytesIO()
                source.save(payload, format="PNG")
                rec = {"id": "photo-id", "name": "photo.png", "kind": "file", "file_type": "PNG", "stored_name": "photo-id.xhv"}
                stored = vault.storage_bucket_dirs()[0] / rec["stored_name"]
                stored.write_text(vault.json.dumps(vault.encrypt_bytes(master_key, payload.getvalue(), "file:photo-id")), encoding="utf-8")
                vault.set_record_storage_path(rec, stored)
                app = object.__new__(vault.VaultApp)
                app.session = vault.Session(master_key, "主密码")

                preview = app.load_record_preview_image(rec, 48)

                self.assertEqual(preview.size, (48, 48))
                red, green, blue = preview.getpixel((24, 24))
                self.assertGreater(red, 180)
                self.assertLess(green, 60)
                self.assertLess(blue, 70)
            finally:
                restore_paths(old_values)

    def test_legacy_encrypted_video_is_not_prepared_or_converted_in_background(self):
        app = object.__new__(vault.VaultApp)
        rec = {"id": "legacy", "name": "legacy.mp4", "kind": "file", "storage": "encrypted"}

        with self.assertRaisesRegex(RuntimeError, "重新导入"):
            app.prepare_record_for_open(rec)

    def test_unsupported_image_decoder_falls_back_to_windows_thumbnail(self):
        with tempfile.TemporaryDirectory() as td:
            old_values = capture_paths()
            try:
                root = Path(td)
                vault.configure_paths(root)
                vault.ensure_decoy_layout()
                vault.TEMP_PATH.mkdir(parents=True, exist_ok=True)
                master_key = b"h" * 32
                rec = {"id": "heic-id", "name": "phone.heic", "kind": "file", "file_type": "HEIC", "stored_name": "heic-id.xhv"}
                stored = vault.storage_bucket_dirs()[0] / rec["stored_name"]
                stored.write_text(vault.json.dumps(vault.encrypt_bytes(master_key, b"fake-heic", "file:heic-id")), encoding="utf-8")
                vault.set_record_storage_path(rec, stored)
                app = object.__new__(vault.VaultApp)
                app.session = vault.Session(master_key, "主密码")
                shell_image = Image.new("RGB", (64, 64), (20, 180, 70))

                with mock.patch("xiaohu_vault.Image.open", side_effect=OSError("unsupported")):
                    with mock.patch("xiaohu_vault.windows_shell_thumbnail", return_value=shell_image):
                        preview = app.load_record_preview_image(rec, 40)

                self.assertEqual(preview.size, (40, 40))
                red, green, blue = preview.getpixel((20, 20))
                self.assertLess(red, 40)
                self.assertGreater(green, 150)
                self.assertLess(blue, 90)
            finally:
                restore_paths(old_values)

if __name__ == "__main__":
    unittest.main()
