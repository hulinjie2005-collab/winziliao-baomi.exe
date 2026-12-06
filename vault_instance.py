"""Per-vault Windows kernel objects. No persistent PID or lock file."""
import ctypes
from ctypes import wintypes
import hashlib
import os
from pathlib import Path


def instance_id(directory):
    path = Path(directory).resolve()
    stat = path.stat()
    identity = f"{stat.st_dev}:{stat.st_ino}" if stat.st_ino else os.path.normcase(str(path))
    return "Global\\HVault_" + hashlib.sha256(identity.encode()).hexdigest()


class Instance:
    def __init__(self, directory):
        self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        k = self.kernel
        k.CreateEventW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
        k.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
        k.CreateEventW.restype = k.CreateMutexW.restype = wintypes.HANDLE
        k.CloseHandle.argtypes = k.SetEvent.argtypes = [wintypes.HANDLE]
        k.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        name = instance_id(directory)
        self.event = k.CreateEventW(None, False, False, name + "_activate")
        if not self.event:
            raise ctypes.WinError(ctypes.get_last_error())
        ctypes.set_last_error(0)
        self.mutex = k.CreateMutexW(None, False, name)
        error = ctypes.get_last_error()
        if not self.mutex:
            k.CloseHandle(self.event)
            raise ctypes.WinError(error)
        self.primary = error != 183
        if not self.primary:
            # A duplicate's message box must never keep the primary instance's lock alive.
            k.CloseHandle(self.mutex)
            self.mutex = None
            k.SetEvent(self.event)

    def activation_requested(self):
        return self.kernel.WaitForSingleObject(self.event, 0) == 0

    def close(self):
        for handle in (self.mutex, self.event):
            if handle:
                self.kernel.CloseHandle(handle)
        self.mutex = self.event = None


def run_single_instance(directory, factory):
    if os.name != "nt":
        return factory().run()
    try:
        guard = Instance(directory)
    except OSError as exc:
        ctypes.windll.user32.MessageBoxW(None, f"无法确认保险柜是否已打开，本次不会写入数据。\n{exc}", "H保险柜", 0x30)
        return
    try:
        if not guard.primary:
            ctypes.windll.user32.MessageBoxW(None, "此保险柜已打开，请使用已有窗口。", "H保险柜", 0x40 | 0x10000)
            guard.kernel.SetEvent(guard.event)
            return
        app = factory()
        def activate():
            if guard.activation_requested():
                if app.root.state() == "iconic":
                    app.root.deiconify()
                top = app.root.grab_current() or app.root
                top = top.winfo_toplevel()
                top.lift()
                top.focus_force()
            app.root.after(200, activate)
        activate()
        app.run()
    finally:
        guard.close()
