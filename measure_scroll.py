"""Exercise the real MessageUI view on Windows without running any account jobs."""
import argparse
import ctypes as c
from ctypes import wintypes as win
import json
import math
import os
from pathlib import Path
import re
import shutil
import statistics
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parent


def sample(title):
    source = (ROOT / "messageui.mika").read_text(encoding="utf-8-sig")
    values = dict(account=1, wa_linked=1, wa_step=3, wa_sync=100, wa_n=30, sel=1,
                  m_n=30, can_send=1)
    for i in range(1, 31):
        for key, value in {
            "wc": f"Conversa {i}", "wl": "AA", "wm": f"Mensagem de teste {i}",
            "mo": i % 2, "mh": "09:30", "mk": 2,
            "mt": f"Mensagem {i}  " + "Vamos testar esta conversa. " * (i % 4 + 1)
        }.items():
            values[f"{key}{i}"] = value

    def seed(match):
        name = match[1]
        if name not in values:
            return match[0]
        return f"  mut {name} = signal({json.dumps(values[name])})"

    source = re.sub(r"^  mut (\w+) = signal\(.*\)$", seed, source, flags=re.M)
    return source.replace('"MessageUI"', json.dumps(title))


def measure(ui, hwnd, name, x, direction, log, steps, hz):
    client = win.RECT()
    origin = win.POINT()
    if not ui.GetClientRect(hwnd, c.byref(client)) or not ui.ClientToScreen(hwnd, c.byref(origin)):
        raise RuntimeError("Lost the test window")
    point = ((origin.x + round(client.right * x)) & 65535) | (((origin.y + client.bottom // 2) & 65535) << 16)
    start = log.stat().st_size if log.exists() else 0
    for i in range(steps):
        delta = direction * (120 if i // 12 % 2 == 0 else -120)
        if not ui.PostMessageW(hwnd, 0x020A, (delta & 65535) << 16, point):
            raise RuntimeError("Cannot post WM_MOUSEWHEEL")
        time.sleep(0.045)
    time.sleep(0.85)
    with log.open("rb") as f:
        f.seek(start)
        lines = f.read().decode().splitlines()
    print(f"{name} ({client.right}x{client.bottom})")
    for tag in ("interval", "render", "paint"):
        samples = [float(v.split()[1]) for v in lines if v.startswith(tag + " ")]
        times = sorted(samples)
        if len(times) < 10:
            raise RuntimeError(f"No usable {tag} timings. Check the host version and scroll targets.")
        p95 = times[math.ceil(len(times) * 0.95) - 1]
        print(f"  {tag:8}  n={len(times):4}  median={statistics.median(times):5.2f} ms  "
              f"p95={p95:5.2f} ms  max={times[-1]:5.2f} ms  >16.7 ms={sum(t > 16.7 for t in times)}")
        if tag == "interval":
            budget = 1000 / hz
            run = worst = 0
            for sample_ms in samples:
                run = run + 1 if sample_ms > budget else 0
                worst = max(run, worst)
            print(f"  first interval={samples[0]:.2f} ms  slowest interval index={samples.index(times[-1]) + 1}")
            print(f"  {hz:g} Hz ({budget:.2f} ms)  over budget={sum(t > budget for t in times)}  "
                  f"longest run over budget={worst}  >2 budgets={sum(t > 2 * budget for t in times)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default=os.getenv("MUI_NATIVE_BIN") or shutil.which("mui-native"))
    parser.add_argument("--steps", type=int, default=48)
    parser.add_argument("--hz", type=float, default=60, help="target refresh rate for the frame budget")
    args = parser.parse_args()
    if not 1 <= args.hz <= 1000:
        parser.error("Expected a refresh rate from 1 to 1000 Hz")
    if not args.host or not Path(args.host).is_file() or args.steps < 12:
        parser.error("Use --host PATH_TO_MUI_NATIVE and at least 12 wheel steps")
    ui = c.windll.user32
    ui.SetProcessDPIAware()
    ui.FindWindowW.restype = win.HWND
    ui.FindWindowW.argtypes = [win.LPCWSTR, win.LPCWSTR]
    ui.PostMessageW.argtypes = [win.HWND, win.UINT, win.WPARAM, win.LPARAM]
    title = f"Scroll test {os.getpid()}"
    # A unique document stem prevents the native launcher from loading messageui.sidecar.
    # Keep the asset paths relative to the project and isolate only the timing log.
    with tempfile.TemporaryDirectory() as temp:
        env = dict(os.environ, MOCIDA_PROFILE="frames", TEMP=temp, TMP=temp)
        log = Path(temp) / "mocida-profile.log"
        with tempfile.NamedTemporaryFile(dir=ROOT, suffix=".mui", delete=False) as f:
            document = Path(f.name)
        try:
            document.write_text(sample(title), encoding="utf-8")
            with subprocess.Popen([Path(args.host).resolve(), document], env=env, cwd=ROOT) as app:
                try:
                    for _ in range(300):
                        hwnd = ui.FindWindowW(None, title)
                        pid = win.DWORD()
                        if hwnd and ui.IsWindowVisible(hwnd):
                            ui.GetWindowThreadProcessId(hwnd, c.byref(pid))
                            if pid.value == app.pid:
                                break
                        if app.poll() is not None:
                            raise RuntimeError("Test view exited during startup")
                        time.sleep(0.1)
                    else:
                        raise RuntimeError("Test window not found")
                    time.sleep(1.2)
                    measure(ui, hwnd, "Conversation", 0.63, 1, log, args.steps, args.hz)
                    measure(ui, hwnd, "Conversation list", 0.18, -1, log, args.steps, args.hz)
                finally:
                    if app.poll() is None:
                        app.terminate()
        finally:
            document.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
