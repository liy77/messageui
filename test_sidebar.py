"""Test real Win32 row actions with synthetic conversations and no account jobs."""
import ctypes as c
from ctypes import wintypes as win
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

if __package__:
    from .measure_scroll import ROOT, sample
else:
    from measure_scroll import ROOT, sample


@unittest.skipUnless(sys.platform == "win32" and os.getenv("MUI_NATIVE_BIN"), "needs Windows and MUI_NATIVE_BIN")
class SidebarTest(unittest.TestCase):
    def test_click_and_context_menu(self):
        ui = c.windll.user32
        ui.SetProcessDPIAware()
        ui.FindWindowW.restype = win.HWND
        ui.FindWindowW.argtypes = [win.LPCWSTR, win.LPCWSTR]
        ui.SendMessageW.argtypes = [win.HWND, win.UINT, win.WPARAM, win.LPARAM]
        ui.SendMessageW.restype = win.LPARAM
        title = f"MessageUI row test {os.getpid()}"
        with tempfile.TemporaryDirectory() as directory:
            view = Path(directory) / "rows.mui"
            shutil.copytree(ROOT / "assets", view.parent / "assets")
            view.write_text(sample(title), encoding="utf8")
            view.with_suffix(".sidecar").write_text("save: sel, cm_k, cm_name, cm_on, cm_x, cm_y\n")
            state = view.parent / ".data" / "rows.saved"

            def signals(expected):
                latest = {}
                for _ in range(100):
                    if state.exists():
                        latest = dict(line.split("=", 1) for line in state.read_text(encoding="utf8").splitlines())
                        if all(latest.get(k) == v for k, v in expected.items()):
                            return latest
                    if app.poll() is not None:
                        self.fail("Preview exited before the row handled input")
                    time.sleep(.1)
                self.fail(f"Expected {expected}, got {latest}")

            with subprocess.Popen([os.environ["MUI_NATIVE_BIN"], str(view)], cwd=ROOT) as app:
                try:
                    signals({"sel": "1", "cm_on": "0"})
                    hwnd = ui.FindWindowW(None, title)
                    self.assertTrue(hwnd)
                    pid = win.DWORD()
                    ui.GetWindowThreadProcessId(hwnd, c.byref(pid))
                    self.assertEqual(pid.value, app.pid)
                    time.sleep(1)  # let the sidebar finish its entrance animation
                    scale = ui.GetDpiForWindow(hwnd) / 96
                    client = win.RECT()
                    ui.GetClientRect(hwnd, c.byref(client))
                    rows = []

                    @c.WINFUNCTYPE(win.BOOL, win.HWND, win.LPARAM)
                    def collect(child, _):
                        rect = win.RECT()
                        ui.GetWindowRect(child, c.byref(rect))
                        ui.MapWindowPoints(None, hwnd, c.byref(rect), 2)
                        width, height = rect.right - rect.left, rect.bottom - rect.top
                        if (ui.IsWindowVisible(child) and abs(width - 244 * scale) <= 1
                                and abs(height - 48 * scale) <= 1 and rect.left < 300 * scale
                                and 0 < rect.top < rect.bottom < client.bottom):
                            rows.append((rect.top, rect.left, child, width // 2, height // 2))
                        return True

                    ui.EnumChildWindows(hwnd, collect, 0)
                    self.assertGreaterEqual(len(rows), 3)
                    # Hover surfaces and row buttons can have identical bounds.
                    top = sorted({r[0] for r in rows})[2]
                    y, x, child, dx, dy = next(r for r in rows if r[0] == top)
                    ui.SendMessageW(child, 0x201, 1, (dy << 16) | dx)
                    ui.SendMessageW(child, 0x202, 0, (dy << 16) | dx)
                    signals({"sel": "3", "cm_on": "0"})
                    point = win.POINT(x + dx, y + dy)
                    ui.ClientToScreen(hwnd, c.byref(point))
                    ui.SendMessageW(hwnd, 0x7B, hwnd, ((point.y & 65535) << 16) | (point.x & 65535))
                    result = signals({"cm_k": "3", "cm_on": "1", "cm_name": "Conversa 3", "sel": "3"})
                    self.assertAlmostEqual(int(result["cm_x"]), (x + dx) / scale, delta=1)
                    self.assertAlmostEqual(int(result["cm_y"]), (y + dy) / scale, delta=1)
                finally:
                    if app.poll() is None:
                        app.terminate()


if __name__ == "__main__":
    unittest.main()
