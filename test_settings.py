import sys
import tkinter as tk
import unittest
from types import SimpleNamespace
from unittest import mock

import xiaohu_vault as host
import vault_settings as settings


class ThemeResolutionTests(unittest.TestCase):
    def test_explicit_preferences_do_not_open_registry(self):
        with mock.patch.dict(sys.modules, {"winreg": None}):
            self.assertEqual(settings.resolve_theme("light"), "light")
            self.assertEqual(settings.resolve_theme("dark"), "dark")
            self.assertEqual(settings.resolve_theme("system"), "dark")
            self.assertEqual(settings.resolve_theme(None), "dark")

    def test_system_reads_current_user_app_theme_each_time_and_falls_back(self):
        reg = mock.MagicMock()
        reg.REG_DWORD = 4
        reg.QueryValueEx.side_effect = [(1, 4), (0, 4), (1, 1), (5, 4), OSError()]
        with mock.patch.dict(sys.modules, {"winreg": reg}):
            for expected in ("light", "dark", "dark", "dark", "dark"):
                self.assertEqual(settings.resolve_theme("system"), expected)
        reg.OpenKey.assert_called_with(reg.HKEY_CURRENT_USER,
                                       r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize")
        reg.QueryValueEx.assert_called_with(reg.OpenKey.return_value.__enter__.return_value,
                                            "AppsUseLightTheme")


def descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from descendants(child)


class SettingsPageTests(unittest.TestCase):
    old_key = "A2" * 10
    new_key = "B3" * 10

    def setUp(self):
        self.root = tk.Tk()
        self.addCleanup(self.root.destroy)
        self.root.geometry("480x360+0+0")
        self.root.attributes("-alpha", 0)
        self.frame = tk.Frame(self.root)
        self.frame.pack(fill="both", expand=True)
        self.app = app = object.__new__(host.VaultApp)
        app.root = self.root
        app.session = host.Session(b"x" * 32, "主密码")
        app.config = {"one_time": {"valid": True, "display": host.encrypt_bytes(
            app.session.master_key, self.old_key.encode("ascii"), "one-time-display")}}
        app.theme = "dark"
        app.theme_preference = "system"
        app.key_revealed = True
        app.save_config = mock.Mock()
        app.set_theme_preference = mock.Mock()

    def render(self):
        self.page = settings.render_settings(self.app, self.frame)
        # On Windows the first Map/Configure events are not idle callbacks.
        self.root.update()

    def action(self, name):
        return next(w for w in descendants(self.page)
                    if isinstance(w, host.RoundedButton) and name in (w.text, w.tooltip))

    def test_preferences_select_requested_mode_not_resolved_color(self):
        self.render()
        choices = {w.cget("value"): w for w in descendants(self.page)
                   if isinstance(w, tk.Radiobutton)}
        self.assertEqual(set(choices), {"light", "dark", "system"})
        self.assertEqual(self.root.getvar(choices["system"].cget("variable")), "system")
        for value in choices:
            choices[value].invoke()
            self.app.set_theme_preference.assert_called_with(value)

    def test_about_shows_release_version_and_date(self):
        self.render()
        labels = " ".join(w.cget("text") for w in descendants(self.page)
                          if isinstance(w, tk.Label))
        self.assertIn("v0.2.0", labels)
        self.assertIn("2026-12-06", labels)

    def test_theme_uses_running_entry_module(self):
        palette = SimpleNamespace(**{k: v for k, v in vars(host).items() if not k.startswith("__")})
        palette.SURFACE = "#252829"
        with mock.patch.dict(sys.modules, {"__main__": palette}), \
                mock.patch.object(host.VaultApp, "__module__", "__main__"):
            self.render()
        self.assertIn(palette.SURFACE, [w.cget("bg") for w in descendants(self.page)
                                        if isinstance(w, tk.Frame)])

    def test_reveal_copy_and_destroy_use_live_widgets(self):
        self.render()
        app = self.app
        self.assertNotIn(self.old_key, app.key_value_label.cget("text"))
        app.key_toggle_button.command()
        self.assertEqual(app.key_value_label.cget("text"), self.old_key)
        with mock.patch.object(self.root, "clipboard_clear"), \
                mock.patch.object(self.root, "clipboard_append") as copy:
            self.action("复制一次性密钥").command()
            copy.assert_called_once_with(self.old_key)
        self.assertEqual(app.key_hint_label.cget("text"), "已复制")
        self.page.destroy()
        self.assertFalse(app.key_revealed)
        for name in ("key_value_label", "key_hint_label", "key_toggle_button"):
            self.assertFalse(hasattr(app, name))
        app.update_key_display()

    def test_cancel_and_confirm_rotation_never_leave_old_key_visible(self):
        self.render()
        app = self.app
        app.key_toggle_button.command()
        rotate = self.action("重新生成").command
        with mock.patch.object(settings.messagebox, "askyesno", return_value=False):
            rotate()
        self.assertEqual(app.current_one_time_key(), self.old_key)
        app.save_config.assert_not_called()

        def saved_dialog(code, first_time):
            self.assertEqual(code, self.new_key)
            self.assertNotIn(self.old_key, app.key_value_label.cget("text"))
            self.assertFalse(first_time)

        app.confirm_new_key = saved_dialog
        with mock.patch.object(settings.messagebox, "askyesno", return_value=True), \
                mock.patch.object(host, "make_one_time_key", return_value=self.new_key):
            rotate()
        self.assertEqual(app.current_one_time_key(), self.new_key)
        app.save_config.assert_called_once_with()
        self.assertFalse(app.key_revealed)
        app.key_toggle_button.command()
        self.assertEqual(app.key_value_label.cget("text"), self.new_key)

    def test_unavailable_key_does_not_leave_revealed_value_or_copy_it(self):
        self.render()
        self.app.key_toggle_button.command()
        self.app.config["one_time"]["valid"] = False
        with mock.patch.object(self.root, "clipboard_append") as copy:
            self.action("复制一次性密钥").command()
            copy.assert_not_called()
        self.assertNotIn(self.old_key, self.app.key_value_label.cget("text"))

    def test_session_change_during_confirmation_cannot_replace_key(self):
        self.render()
        original = self.app.config["one_time"].copy()

        def switch_session(*args, **kwargs):
            self.app.session = host.Session(b"y" * 32, "主密码")
            return True

        with mock.patch.object(settings.messagebox, "askyesno", side_effect=switch_session):
            self.action("重新生成").command()
        self.assertEqual(self.app.config["one_time"], original)

    def test_restricted_render_drops_old_controls_and_never_reads_key(self):
        self.render()
        self.app.key_toggle_button.command()
        old_page = self.page
        for session in (host.Session(b"x" * 32, "一次性密钥"), None):
            self.app.session = session
            with mock.patch.object(self.app, "current_one_time_key",
                                   side_effect=AssertionError("restricted key access")):
                self.render()
            self.assertFalse(old_page.winfo_exists())
            self.assertFalse(hasattr(self.app, "key_value_label"))
            self.assertFalse(any(isinstance(w, host.RoundedButton)
                                 for w in descendants(self.page)))
            self.assertFalse(self.app.key_revealed)

    def test_replaced_page_commands_cannot_access_new_session(self):
        self.render()
        toggle = self.app.key_toggle_button.command
        copy = self.action("复制一次性密钥").command
        rotate = self.action("重新生成").command
        self.app.session = host.Session(b"x" * 32, "主密码")
        self.render()
        with mock.patch.object(self.app, "current_one_time_key") as read, \
                mock.patch.object(settings.messagebox, "askyesno") as ask, \
                mock.patch.object(self.root, "clipboard_clear") as clear:
            toggle()
            copy()
            rotate()
        read.assert_not_called()
        ask.assert_not_called()
        clear.assert_not_called()
        self.assertFalse(self.app.key_revealed)

    def test_narrow_page_scrolls_over_labels_and_does_not_clip_options(self):
        self.root.geometry("280x245")
        self.render()
        canvas = next(w for w in descendants(self.page) if type(w) is tk.Canvas)
        radios = [w for w in descendants(self.page) if isinstance(w, tk.Radiobutton)]
        for widget in radios:
            self.assertLessEqual(widget.winfo_rootx() + widget.winfo_reqwidth(),
                                 canvas.winfo_rootx() + canvas.winfo_width())
        self.assertLess(canvas.yview()[1], 1)
        label = next(w for w in descendants(self.page) if isinstance(w, tk.Label))
        label.event_generate("<MouseWheel>", delta=-120)
        self.root.update_idletasks()
        self.assertGreater(canvas.yview()[0], 0)
        canvas.yview_moveto(1)
        self.assertAlmostEqual(canvas.yview()[1], 1)


if __name__ == "__main__":
    unittest.main()
