"""Worker-side vault transfers. Only the Tk event pump may commit an index."""

import base64
import hashlib
import hmac
import os
from pathlib import Path, PureWindowsPath
import queue
import secrets
import stat
import sys
import tempfile
import threading
from tkinter import Frame, Label, Toplevel, messagebox, ttk
import zipfile


# A full chunk ends at both a keystream block and a base64 group boundary.
CHUNK = 192 * 1024
B64_CHUNK = CHUNK // 3 * 4
MAX_MEMBERS = 32768
MAX_CENTRAL = 16 * 1024 * 1024


def _blocks(stream):
    while data := stream.read(CHUNK):
        yield data


def _sync(stream):
    stream.flush()
    os.fsync(stream.fileno())


def _keys(host, key, rid, nonce):
    label = ("file:" + rid).encode("utf-8")
    return (hmac.new(host.subkey(key, b"enc:" + label), nonce, "sha256"),
            hmac.new(host.subkey(key, b"mac:" + label), nonce, "sha256"))


def _xor(data, prefix, offset):
    def block(counter):
        state = prefix.copy()
        state.update(counter.to_bytes(8, "big"))
        return state.digest()

    first, skip = divmod(offset, 32)
    count = (skip + len(data) + 31) // 32
    pad = b"".join(block(i) for i in range(first, first + count))[skip:skip + len(data)]
    return (int.from_bytes(data, "little") ^ int.from_bytes(pad, "little")).to_bytes(
        len(data), "little")


def _encrypt(host, key, rid, source, out, progress):
    nonce = secrets.token_bytes(16)
    prefix, mac = _keys(host, key, rid, nonce)
    out.write(b'{"nonce":"' + base64.b64encode(nonce) + b'","cipher":"')
    digest = hashlib.sha256()
    size = os.fstat(source.fileno()).st_size
    offset = 0
    for plain in _blocks(source):
        digest.update(plain)
        cipher = _xor(plain, prefix, offset)
        mac.update(cipher)
        out.write(base64.b64encode(cipher))
        offset += len(plain)
        progress("加密", offset, size)
    out.write(b'","tag":"' + base64.b64encode(mac.digest()) + b'"}')
    return digest.digest(), offset


def _fields(stream):
    """Locate the unescaped base64 fields written by json.dumps, in any order."""
    def token():
        c = stream.read(1)
        while c and c in b" \t\r\n":
            c = stream.read(1)
        return c

    def expect(value):
        if token() != value:
            raise ValueError("无效的加密文件格式。")

    def quoted(limit):
        result = bytearray()
        while len(result) <= limit:
            c = stream.read(1)
            if c == b'"':
                return bytes(result)
            if not c:
                break
            result += c
        raise ValueError("无效的加密文件字段。")

    fields = {}
    expect(b"{")
    while True:
        expect(b'"')
        name = quoted(8)
        if name in fields or name not in (b"nonce", b"tag", b"cipher"):
            raise ValueError("无效或重复的加密文件字段。")
        expect(b":")
        expect(b'"')
        if name == b"cipher":
            start = stream.tell()
            while data := stream.read(B64_CHUNK):
                end = data.find(b'"')
                if end >= 0:
                    stream.seek(end + 1 - len(data), os.SEEK_CUR)
                    break
            else:
                raise ValueError("密文不完整。")
            fields[name] = start, stream.tell() - 1 - start
        else:
            fields[name] = base64.b64decode(quoted(64), validate=True)
        delimiter = token()
        if delimiter == b"}":
            break
        if delimiter != b",":
            raise ValueError("无效的加密文件分隔符。")
    if (token() or len(fields) != 3 or len(fields[b"nonce"]) != 16
            or len(fields[b"tag"]) != 32):
        raise ValueError("加密文件头损坏。")
    return fields


def _decrypt(host, key, rid, source, out, progress):
    fields = _fields(source)
    prefix, mac = _keys(host, key, rid, fields[b"nonce"])
    start, length = fields[b"cipher"]
    source.seek(start)
    left, offset = length, 0
    while left:
        data = source.read(min(left, B64_CHUNK))
        if not data:
            raise ValueError("密文不完整。")
        left -= len(data)
        if left and b"=" in data:
            raise ValueError("密文编码损坏。")
        cipher = base64.b64decode(data, validate=True)
        mac.update(cipher)
        out.write(_xor(cipher, prefix, offset))
        offset += len(cipher)
        progress("解密", length - left, length)
    if not hmac.compare_digest(fields[b"tag"], mac.digest()):
        raise ValueError("文件校验失败。")
    return offset


def _copy(source, out, progress, phase, size):
    digest = hashlib.sha256()
    offset = 0
    for data in _blocks(source):
        if out is not None:
            out.write(data)
        digest.update(data)
        offset += len(data)
        progress(phase, offset, size)
    return digest.digest(), offset


def _component(name):
    if (not name or name.endswith((".", " ")) or PureWindowsPath(name).is_reserved()
            or any(ord(c) < 32 or c in '<>:"/\\|?*' for c in name)):
        raise ValueError("文件名不安全。")
    return name


def _plain(path):
    s = path.lstat()
    if (getattr(s, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or not (stat.S_ISREG(s.st_mode) or stat.S_ISDIR(s.st_mode))):
        raise ValueError(f"不支持链接或特殊文件：{path.name}")
    return s


def _signature(s):
    return s.st_dev, s.st_ino, s.st_mode, s.st_size, s.st_mtime_ns


def _location(path):
    path = Path(path).absolute()
    if ".." in path.parts:
        raise ValueError("无效的相对路径。")
    for parent in (*reversed(path.parents), path):
        try:
            _plain(parent)
        except FileNotFoundError:
            break
    return path


def _move(source, target):
    """Same-volume, atomic, no replacement (including empty directories)."""
    if os.name == "nt":
        source.rename(target)
    elif sys.platform.startswith("linux"):
        import ctypes
        rename = ctypes.CDLL(None, use_errno=True).renameat2
        if rename(-100, os.fsencode(source), -100, os.fsencode(target), 1):
            err = ctypes.get_errno()
            raise OSError(err, os.strerror(err), target)
    else:
        raise OSError("当前系统不支持安全移动。")


def _walk(root):
    def visit(path):
        s = _plain(path)
        yield path, s
        if stat.S_ISDIR(s.st_mode):
            with os.scandir(path) as entries:
                for entry in entries:
                    _component(entry.name)
                    yield from visit(path / entry.name)
    for i, pair in enumerate(visit(root)):
        if i >= MAX_MEMBERS or len(str(pair[0].relative_to(root))) > 1024:
            raise ValueError("文件夹条目或路径长度超过安全上限。")
        yield pair


def _read_checked(path, initial, reader):
    with path.open("rb") as stream:
        sig = _signature(initial)
        if _signature(os.fstat(stream.fileno())) != sig:
            raise OSError("文件已更改。")
        digest, size = reader(stream)
        if size != initial.st_size or _signature(os.fstat(stream.fileno())) != sig:
            raise OSError("读取期间文件已更改。")
        return digest


def _pack(root, spool, progress):
    manifest = {}
    with zipfile.ZipFile(spool, "w", zipfile.ZIP_DEFLATED) as archive:
        for path, s in _walk(root):
            rel = path.relative_to(root)
            name = (Path(root.name) / rel).as_posix()
            digest = None
            if stat.S_ISDIR(s.st_mode):
                archive.writestr(name + "/", b"")
            else:
                with archive.open(name, "w", force_zip64=True) as out:
                    digest = _read_checked(path, s, lambda stream: _copy(
                        stream, out, progress, "打包", s.st_size))
            manifest[rel] = _signature(s), digest
    return manifest


def _retire(source, manifest, progress):
    """Isolate the exact entry before checking it. Never rmtree an original."""
    holding = Path(tempfile.mkdtemp(prefix=".hv-verify-", dir=source.parent))
    staged = holding / source.name
    try:
        _move(source, staged)
        try:
            seen = 0
            for path, s in _walk(staged):
                expected = manifest.get(path.relative_to(staged))
                if not expected or _signature(s) != expected[0]:
                    raise OSError("原资料已更改，未删除。")
                if expected[1] is not None:
                    digest = _read_checked(path, s, lambda stream: _copy(
                        stream, None, progress, "核对原件", s.st_size))
                    if digest != expected[1]:
                        raise OSError("原资料内容已更改，未删除。")
                seen += 1
            if seen != len(manifest):
                raise OSError("原文件夹已更改，未删除。")
            # Children precede parents; an unexpected new entry prevents rmdir.
            for rel in reversed(manifest):
                path = staged / rel
                sig, digest = manifest[rel]
                if digest is None:
                    path.rmdir()
                elif _signature(_plain(path)) == sig:
                    path.unlink()
                else:
                    raise OSError("原资料已更改，未删除。")
        except Exception:
            try:
                _move(staged, source)
            except OSError as exc:
                raise OSError(f"无法恢复原位置，原资料保留在：{staged}") from exc
            raise
    finally:
        if not os.path.lexists(staged):
            holding.rmdir()


def _zip_limits(stream):
    # ZipFile reads the entire central directory in its constructor.
    end = zipfile._EndRecData(stream)
    if (not end or end[zipfile._ECD_ENTRIES_TOTAL] > MAX_MEMBERS
            or end[zipfile._ECD_SIZE] > MAX_CENTRAL):
        raise ValueError("压缩包目录无效或超过安全上限。")
    stream.seek(0)


def _unpack(spool, folder, progress):
    folder.mkdir()
    with spool.open("rb") as stream:
        _zip_limits(stream)
        with zipfile.ZipFile(stream) as archive:
            if len(archive.infolist()) > MAX_MEMBERS:
                raise ValueError("压缩包内条目过多。")
            for member in archive.infolist():
                name = member.orig_filename
                kind = stat.S_IFMT(member.external_attr >> 16)
                if (len(name) > 2048 or "\0" in name or "\\" in name
                        or kind not in (0, stat.S_IFDIR, stat.S_IFREG)
                        or member.external_attr & stat.FILE_ATTRIBUTE_REPARSE_POINT):
                    raise ValueError("压缩包内包含无效路径或特殊文件。")
                parts = name.removesuffix("/").split("/")
                target = folder.joinpath(*(_component(part) for part in parts))
                if member.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(member) as src, target.open("xb") as out:
                        _, size = _copy(src, out, progress, "解包", member.file_size)
                        if size != member.file_size:
                            raise ValueError("压缩包文件长度不符。")
                        _sync(out)
    # Old archives store the original root name; the record may have been renamed.
    children = list(folder.iterdir())
    return children[0] if len(children) == 1 and children[0].is_dir() else folder


def _import_one(host, key, source, request, progress):
    source = _location(source)
    _component(source.name)
    data = host.DATA_ROOT.resolve()
    if source.is_relative_to(data) or data.is_relative_to(source):
        raise ValueError("不能移动保险柜数据目录或其上级目录。")
    initial = _plain(source)
    folder = stat.S_ISDIR(initial.st_mode)
    raw = not folder and host.is_video_name(source)
    rid = secrets.token_hex(16)
    name = rid + (".xhraw" if raw else ".xhv")
    blob = _location(host.choose_storage_bucket() / name)
    record = dict(id=rid, name=source.name, kind="folder" if folder else "file",
                  file_type=host.file_type_for(source, folder), imported_at=host.now_text(),
                  last_opened_at=None, open_count=0, last_open_method=None,
                  exported=False, deleted=False)
    host.set_record_storage_path(record, blob)
    with tempfile.TemporaryDirectory(prefix=".hv-in-", dir=blob.parent) as temp:
        stage = Path(temp) / "blob"
        with stage.open("xb") as out:
            if folder:
                with tempfile.TemporaryFile(dir=temp) as spool:
                    manifest = _pack(source, spool, progress)
                    spool.flush()
                    _zip_limits(spool)
                    _, size = _encrypt(host, key, rid, spool, out, progress)
            else:
                def write(stream):
                    if raw:
                        return _copy(stream, out, progress, "复制", initial.st_size)
                    return _encrypt(host, key, rid, stream, out, progress)
                digest = _read_checked(source, initial, write)
                manifest = {Path("."): (_signature(initial), digest)}
                size = initial.st_size
            _sync(out)
        record["size"] = size
        if raw:
            record["storage"] = "raw-video"
        _move(stage, blob)
        try:
            request("commit", record)
        except Exception:
            blob.unlink()
            raise
    _retire(source, manifest, progress)


def _publish(staged, dest, name):
    path = Path(name)
    index = 0
    while True:
        target = dest / (name if not index else f"{path.stem} ({index}){path.suffix}")
        try:
            _move(staged, target)
            return target
        except FileExistsError:
            index += 1


def _export_one(host, key, rec, dest, request, progress):
    name = _component(rec["name"])
    rid = _component(rec["id"])
    _component(rec["stored_name"])
    dest = _location(dest)
    if dest.is_relative_to(host.DATA_ROOT.resolve()):
        raise ValueError("不能导出到保险柜数据目录。")
    dest.mkdir(parents=True, exist_ok=True)
    # record_storage_path can repair legacy metadata; never pass a live record.
    blob = _location(host.record_storage_path(dict(rec)))
    if not blob.is_relative_to(host.DATA_ROOT.resolve()) or blob.name != rec["stored_name"]:
        raise ValueError("无效的资料存储位置。")
    initial = _plain(blob)
    raw = rec.get("storage") == "raw-video"
    with tempfile.TemporaryDirectory(prefix=".hv-out-", dir=dest) as temp:
        payload = Path(temp) / "payload"
        with payload.open("xb") as out:
            def write(stream):
                if raw:
                    return _copy(stream, out, progress, "复制", initial.st_size)
                digest, length = _copy(stream, None, progress, "核对密文", initial.st_size)
                stream.seek(0)
                _decrypt(host, key, rid, stream, out, progress)
                return digest, length
            digest = _read_checked(blob, initial, write)
            if out.tell() != rec.get("size", out.tell()):
                raise ValueError("文件长度与记录不符。")
            _sync(out)
        staged = (_unpack(payload, Path(temp) / "folder", progress)
                  if rec.get("kind") == "folder" else payload)
        request("check", rec)
        published = _publish(staged, dest, name)
        try:
            request("commit", rec)
        except Exception as exc:
            raise OSError(f"副本已保存在 {published}；保险柜记录未删除：{exc}") from exc
    try:
        _retire(blob, {Path("."): (_signature(initial), digest)}, progress)
    except Exception as exc:
        raise OSError(f"已导出至 {published}，清理存储文件 {blob} 失败：{exc}") from exc


class _Window:
    def __init__(self, root, title, palette):
        win = self.win = Toplevel(root)
        try:
            win.withdraw()
            win.title(title)
            win.transient(root)
            win.resizable(False, False)
            win.protocol("WM_DELETE_WINDOW", lambda: None)
            bg = palette.SURFACE
            win.configure(bg=bg)
            panel = Frame(win, padx=22, pady=18, bg=bg)
            panel.pack(fill="both", expand=True)
            headline = Frame(panel, bg=bg)
            headline.pack(fill="x")
            Label(headline, text=title, bg=bg, fg=palette.TEXT, font=("Microsoft YaHei UI", 13, "bold")).pack(side="left")
            self.items = Label(headline, bg=bg, fg=palette.TEAL_DARK, font=("Microsoft YaHei UI", 9))
            self.items.pack(side="right")
            self.label = Label(panel, text="正在准备…", bg=bg, fg=palette.TEXT, anchor="w",
                               justify="left", wraplength=365, font=("Microsoft YaHei UI", 10))
            self.label.pack(fill="x", pady=(13, 2))
            style = "VaultTransfer.Horizontal.TProgressbar"
            ttk.Style(win).configure(style, troughcolor=palette.SURFACE_SOFT, background=palette.TEAL,
                                     bordercolor=palette.BORDER, lightcolor=palette.TEAL, darkcolor=palette.TEAL)
            self.bar = ttk.Progressbar(panel, length=368, maximum=100, style=style, mode="indeterminate")
            self.bar.pack(fill="x", pady=8)
            self.bar.start(20)
            self.unknown = True
            self.detail = Label(panel, bg=bg, fg=palette.MUTED, font=("Microsoft YaHei UI", 9))
            self.detail.pack(anchor="w")
            win.update_idletasks()
            x = root.winfo_rootx() + (root.winfo_width()-win.winfo_reqwidth())//2
            y = root.winfo_rooty() + (root.winfo_height()-win.winfo_reqheight())//2
            win.geometry(f"+{max(0,x)}+{max(0,y)}")
            win.deiconify()
            win.grab_set()
        except Exception:
            win.destroy()
            raise

    def progress(self, index, count, name, phase, done, total):
        self.items.configure(text=f"第 {index} / {count} 项")
        self.label.configure(text=name)
        unknown = phase == "准备"
        if self.unknown != unknown:
            self.bar.stop()
            self.bar.configure(mode="indeterminate" if unknown else "determinate")
            if unknown:
                self.bar.start(20)
            self.unknown = unknown
        if unknown:
            self.detail.configure(text="正在准备文件…")
        else:
            percent = min(100, round(100 * done / total)) if total else 100
            self.bar.configure(value=percent)
            size = f"{done:,} / {total:,} B" if total < 1048576 else f"{done/1048576:.1f} / {total/1048576:.1f} MiB"
            self.detail.configure(text=f"{phase}    {percent}%    ·    {size}")

    def close(self):
        self.win.destroy()


def _commit(app, session, importing, action, rec):
    if app.session is not session:
        raise RuntimeError("保险柜会话已更改。")
    rid = rec["id"]
    matches = [item for item in app.records if item["id"] == rid]
    if importing:
        if matches:
            raise ValueError("记录编号重复。")
    elif (matches != [rec] or any(item["id"] != rid and
            item.get("stored_name") == rec["stored_name"] for item in app.records)):
        raise ValueError("资料记录已更改或存储位置不唯一。")
    if action == "check":
        return
    original, history = app.records, app.history
    try:
        app.records = original + [rec] if importing else [r for r in original if r["id"] != rid]
        app.history = history.copy()
        app.add_history("导入" if importing else "导出", rec["name"], save=False)
        app.save_records()
    except Exception:
        app.records, app.history = original, history
        raise
    if not importing:
        app.checked_ids.discard(rid)
        if app.selected_id == rid:
            app.selected_id = None


def _start(app, items, dest):
    if (getattr(app, "_transfer_active", False) or getattr(app, "_open_in_progress", False)
            or not app.session):
        return False
    importing = dest is None
    items = tuple(Path(item) if importing else dict(item) for item in items)
    if not items:
        return False
    host = next(sys.modules[c.__module__] for c in type(app).__mro__ if "save_records" in vars(c)
                and hasattr(sys.modules[c.__module__], "choose_storage_bucket"))
    session, key = app.session, app.session.master_key
    title = "导入资料" if importing else "导出资料"
    events = queue.SimpleQueue()
    responses = queue.SimpleQueue()
    progress_lock = threading.Lock()
    latest = None
    active_view = None
    app._transfer_active = True

    def request(action, rec):
        events.put((action, rec))
        error = responses.get()
        if error is not None:
            raise RuntimeError(error)

    def worker():
        nonlocal latest
        count, issues, failures = 0, [], 0
        try:
            for index, item in enumerate(items, 1):
                name = item.name if importing else item.get("name", "?")

                def progress(phase, done, total):
                    nonlocal latest
                    with progress_lock:
                        latest = index, len(items), name, phase, done, total
                progress("准备", 0, 0)
                try:
                    if importing:
                        _import_one(host, key, item, request, progress)
                    else:
                        _export_one(host, key, item, dest, request, progress)
                    count += 1
                except Exception as exc:
                    failures += 1
                    if len(issues) < 8:
                        issues.append(f"{name}：{exc}")
        finally:
            events.put(("done", (count, failures, issues)))

    def poll():
        nonlocal latest
        with progress_lock:
            update, latest = latest, None
        if update:
            active_view.progress(*update)
        try:
            action, data = events.get_nowait()
        except queue.Empty:
            pass
        else:
            if action == "done":
                try:
                    active_view.close()
                    if hasattr(app, "file_view_host") and app.session is session:
                        app.refresh_list()
                finally:
                    app._transfer_active = False
                count, failures, issues = data
                summary = f"已完成 {count} 项。"
                if failures:
                    messagebox.showwarning(title, summary + f"\n{failures} 项需要检查：\n" + "\n".join(issues),
                                           parent=app.root)
                else:
                    messagebox.showinfo(title, summary, parent=app.root)
                return
            try:
                _commit(app, session, importing, action, data)
            except Exception as exc:
                responses.put(str(exc))
            else:
                responses.put(None)
        app.root.after(40, poll)

    try:
        active_view = _Window(app.root, title, host)
        # Schedule the only Tk event pump before starting the disk worker.
        timer = app.root.after(0, poll)
        try:
            threading.Thread(target=worker, name="VaultTransfer", daemon=True).start()
        except Exception:
            app.root.after_cancel(timer)
            raise
    except Exception:
        app._transfer_active = False
        if active_view is not None:
            active_view.close()
        raise
    return True


def start_import(app, paths):
    """Start a move into the unlocked vault on the UI thread; return accepted."""
    return _start(app, paths, None)


def start_export(app, records, dest):
    """Start a move out of the unlocked vault on the UI thread; return accepted."""
    return _start(app, records, Path(dest))
