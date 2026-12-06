"""Settings for the H vault desktop application."""

import sys
import tkinter as tk
from tkinter import messagebox, ttk


VERSION = "v0.2.0"
RELEASE_DATE = "2026-12-06"
_FONT = "Microsoft YaHei UI"


def resolve_theme(preference):
    if preference in ("light", "dark"):
        return preference
    if preference == "system":
        try:
            import winreg

            path = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
                value, kind = winreg.QueryValueEx(key, "AppsUseLightTheme")
            if kind == winreg.REG_DWORD and value == 1:
                return "light"
        except (ImportError, OSError):
            pass
    return "dark"


def _label(parent, text, color, size=10, weight="normal"):
    label = tk.Label(parent, text=text, bg=parent.cget("bg"), fg=color,
                     font=(_FONT, size, weight), anchor="w", justify="left",
                     padx=0, pady=0, wraplength=1)
    label.pack(fill="x", pady=2)
    label.bind("<Configure>", lambda e: label.configure(wraplength=max(1, e.width)))
    return label


def _appearance(app, parent, ui):
    preference = tk.StringVar(parent, value=app.theme_preference)
    _label(parent, "外观模式", ui.MUTED, 9)
    row = tk.Frame(parent, bg=ui.SURFACE)
    row.pack(fill="x", pady=(9, 0))
    choices = []
    for value, title in (("light", "浅色"), ("dark", "深色"), ("system", "跟随 Windows")):
        button = tk.Radiobutton(row, text=title, value=value, variable=preference,
                                command=lambda: app.set_theme_preference(preference.get()),
                                bg=ui.SURFACE_SOFT, fg=ui.TEXT, selectcolor=ui.TEAL_SOFT,
                                activebackground=ui.SURFACE_SOFT, activeforeground=ui.TEXT,
                                highlightbackground=ui.SURFACE, highlightcolor=ui.TEAL,
                                font=(_FONT, 10), indicatoron=False, borderwidth=1,
                                relief="flat", overrelief="groove", padx=12, pady=6, anchor="center")
        choices.append(button)
        button.grid(row=0, column=len(choices) - 1, sticky="w")

    def fit(event):
        stacked = sum(c.winfo_reqwidth() for c in choices) > event.width
        for i, choice in enumerate(choices):
            choice.grid_configure(row=i if stacked else 0, column=0 if stacked else i)

    row.bind("<Configure>", fit)


def _key_section(app, page, parent, ui):
    session = app.session
    if not session or session.unlock_method != "主密码":
        _label(parent, "仅主密码解锁后可查看、复制或重新生成密钥。", ui.MUTED)
        return

    _label(parent, "当前密钥  ·  主密码会话", ui.MUTED, 9)
    field = tk.Frame(parent, bg=ui.SURFACE_SOFT, highlightthickness=1, highlightbackground=ui.BORDER)
    field.pack(fill="x", pady=(4, 0))
    value_label = tk.Label(field, text="", anchor="w", width=5, bg=ui.SURFACE_SOFT,
                           fg=ui.TEXT, font=("Consolas", 12), padx=10, pady=6)
    value_label.pack(side="left", fill="x", expand=True)
    app.key_value_label = value_label
    actions = tk.Frame(parent, bg=ui.SURFACE)
    actions.pack(fill="x", pady=(5, 0))
    hint = tk.Label(actions, text="生成后，旧密钥立即失效。", anchor="w", font=(_FONT, 9),
                    bg=ui.SURFACE, fg=ui.MUTED)
    hint.pack(side="left")
    actions.bind("<Configure>", lambda e: hint.config(wraplength=max(40,e.width-100)))

    def authorized():
        if getattr(app, "_settings_page", None) is not page:
            return False
        if app.session is session and session.unlock_method == "主密码":
            return True
        app.key_revealed = False
        value_label.configure(text="本次解锁不可查看", fg=ui.MUTED)
        app.key_hint_label.configure(text="")
        return False

    def toggle():
        if authorized():
            app.key_revealed = not app.key_revealed and bool(app.current_one_time_key())
            app.update_key_display()

    def copy():
        if not authorized():
            return
        key = app.current_one_time_key()
        if not key:
            app.key_revealed = False
            app.update_key_display()
            app.key_hint_label.configure(text="请先生成新密钥")
            return
        app.root.clipboard_clear()
        app.root.clipboard_append(key)
        app.key_hint_label.configure(text="已复制")

    def regenerate():
        if not authorized():
            return
        confirmed = messagebox.askyesno("重新生成一次性密钥",
                                        "生成后，旧密钥将立即失效。是否继续？",
                                        parent=page, default=messagebox.NO)
        # A modal dialog runs a nested event loop; the vault may have locked.
        if authorized() and confirmed:
            app.key_revealed = False
            app.key_hint_label.configure(text="")
            app.update_key_display()
            app.generate_new_one_time_key()

    def button(**kwargs):
        control = ui.RoundedButton(actions if kwargs.get("text") else field, height=32, radius=6, bg=ui.SURFACE_SOFT,
                                   fg=ui.TEXT, activebackground=ui.NEUTRAL_HOVER, **kwargs)
        control.pack(side="right", padx=(0, 4))
        return control

    app.key_toggle_button = button(icon="\ue7b3", tooltip="显示或隐藏一次性密钥",
                                   width=34, command=toggle)
    button(icon="\ue8c8", tooltip="复制一次性密钥", width=34, command=copy)
    button(text="重新生成", width=82, command=regenerate)
    app.key_hint_label = _label(parent, "", ui.MUTED, 9)
    app.update_key_display()


def render_settings(app, master):
    """Mount a settings page in master; destroying it drops its key controls."""
    ui = sys.modules[app.__class__.__module__]
    previous = getattr(app, "_settings_page", None)
    if previous is not None:
        previous.destroy()
    page = tk.Frame(master, bg=ui.APP_BG)
    page.pack(fill="both", expand=True)
    app._settings_page = page
    app.key_revealed = False

    def cleanup(event):
        if event.widget is page and getattr(app, "_settings_page", None) is page:
            app.key_revealed = False
            for name in ("key_value_label", "key_toggle_button", "key_hint_label", "_settings_page"):
                if hasattr(app, name):
                    delattr(app, name)

    page.bind("<Destroy>", cleanup)
    canvas = tk.Canvas(page, bg=ui.APP_BG, highlightthickness=0, borderwidth=0)
    scroll = ttk.Scrollbar(page, style="Vault.Vertical.TScrollbar", command=canvas.yview)
    scroll.pack(side="right", fill="y")
    canvas.configure(yscrollcommand=scroll.set, yscrollincrement=18)
    canvas.pack(fill="both", expand=True)
    body = tk.Frame(canvas, bg=ui.SURFACE, padx=24, pady=14)
    window = canvas.create_window(0, 0, anchor="nw", window=body)
    canvas.bind("<Configure>", lambda e: canvas.itemconfigure(window, width=e.width))
    body.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox(window)))
    _label(body, "设置", ui.TEXT, 19, "bold")

    def section(title):
        tk.Frame(body, height=1, bg=ui.BORDER).pack(fill="x", pady=(12, 6))
        frame = tk.Frame(body, bg=ui.SURFACE, pady=4)
        frame.pack(fill="x")
        _label(frame, title, ui.TEXT, 13, "bold")
        return frame

    _appearance(app, section("个性化"), ui)
    _key_section(app, page, section("一次性密钥"), ui)
    about = section("关于与更新")
    _label(about, f"{ui.APP_NAME}  {VERSION}  ·  {RELEASE_DATE}", ui.TEXT)
    for group, note in (
            ("新增功能", "支持跟随 Windows 外观；主题与一次性密钥统一在设置中管理。"),
            ("文件传输", "导入和导出提供独立进度窗口，显示当前项目、处理阶段和传输结果。"),
            ("界面性能", "复用导航和列表控件，按可见区域加载封面，减少切换分类时的闪动。"),
            ("启动保护", "同一目录只运行一个保险柜实例；再次启动时提示并唤起原窗口。"),
            ("升级说明", "保留原数据目录，关闭保险柜后仅替换主程序，无需重新导入文件。")):
        _label(about, group + "   ·   " + note, ui.MUTED, 9)

    def wheel(event):
        if event.delta:
            steps = max(1, abs(event.delta) // 120)
            canvas.yview_scroll(-steps if event.delta > 0 else steps, "units")
        return "break"

    def bind_wheel(widget):
        widget.bind("<MouseWheel>", wheel, add="+")
        for child in widget.winfo_children():
            bind_wheel(child)

    bind_wheel(canvas)
    return page
