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


def measure(ui, hwnd, name, x, direction, log, steps, hz, precision, input_hz=125):
    client = win.RECT()
    origin = win.POINT()
    if not ui.GetClientRect(hwnd, c.byref(client)) or not ui.ClientToScreen(hwnd, c.byref(origin)):
        raise RuntimeError("Lost the test window")
    point = ((origin.x + round(client.right * x)) & 65535) | (((origin.y + client.bottom // 2) & 65535) << 16)
    start = log.stat().st_size if log.exists() else 0
    # Each batch covers the same travel as a wheel detent. Keep input
    # cadence independent of the time spent handling earlier events.
    count, step, interval = (1, 120, 0.045)
    if precision:
        # Hold distance and speed fixed while varying the sampling rate.
        count = input_hz * 80 // 1000
        step, interval = 120 // count, 1 / input_hz
    began = deadline = time.perf_counter()
    for i in range(steps * count):
        delta = direction * (step if i // (12 * count) % 2 == 0 else -step)
        if not ui.PostMessageW(hwnd, 0x020A, (delta & 65535) << 16, point):
            raise RuntimeError("Cannot post WM_MOUSEWHEEL")
        deadline += interval
        remaining = deadline - time.perf_counter()
        if remaining > 0:
            time.sleep(remaining)
        else:
            deadline = time.perf_counter()
    # Record only a byte offset while the wheel is moving. Parse after the
    # glide settles so reading the profile does not compete with the renderer.
    active_end = log.stat().st_size
    elapsed = time.perf_counter() - began
    time.sleep(0.85)
    with log.open("rb") as f:
        f.seek(start)
        data = f.read()
    lines = data.decode().splitlines()
    active = data[:active_end-start].splitlines()
    paints = sum(line.startswith(b"paint ") for line in active)
    print(f"{name} ({client.right}x{client.bottom})")
    print(f"  wheel input={elapsed:.3f} s  paint callbacks={paints}  callbacks/s={paints/elapsed:.1f}")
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
            rate = 1000 / statistics.mean(samples)
            p99 = times[math.ceil(len(times) * 0.99) - 1]
            print(f"  loop rate={rate:.1f} Hz  p99={p99:.2f} ms  >1.5 budgets={sum(t > 1.5 * budget for t in times)}")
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
    parser.add_argument("--precision", action="store_true",
                        help="send small wheel deltas over 80 ms per step")
    parser.add_argument("--input-hz", type=int, choices=(125, 250, 500), default=125,
                        help="precision input samples per second, independent of the target frame rate")
    parser.add_argument("--list-only", action="store_true", help="exercise only the conversation sidebar")
    parser.add_argument("--runs", type=int, default=1, help="passes in the same window")
    parser.add_argument("--warmup", type=float, default=1.2, help="seconds after the first paint")
    args = parser.parse_args()
    if args.runs < 1 or not math.isfinite(args.warmup) or args.warmup < 0:
        parser.error("Use at least one pass and a nonnegative warmup")
    if not 1 <= args.hz <= 1000:
        parser.error("Expected a refresh rate from 1 to 1000 Hz")
    if not args.host or not Path(args.host).is_file() or args.steps < 12:
        parser.error("Use --host PATH_TO_MUI_NATIVE and at least 12 wheel steps")
    ui = c.windll.user32
    ui.SetProcessDPIAware()
    ui.FindWindowW.restype = win.HWND
    ui.FindWindowW.argtypes = [win.LPCWSTR, win.LPCWSTR]
    ui.GetWindowThreadProcessId.argtypes = [win.HWND, c.POINTER(win.DWORD)]
    ui.IsWindowVisible.argtypes = [win.HWND]
    ui.GetClientRect.argtypes = [win.HWND, c.POINTER(win.RECT)]
    ui.ClientToScreen.argtypes = [win.HWND, c.POINTER(win.POINT)]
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
                    for _ in range(600):
                        hwnd = ui.FindWindowW(None, title)
                        pid = win.DWORD()
                        if hwnd and ui.IsWindowVisible(hwnd):
                            ui.GetWindowThreadProcessId(hwnd, c.byref(pid))
                            # The HWND can become visible before the cold renderer
                            # has populated the scroll areas. Wait for its first frame.
                            if pid.value == app.pid and log.exists() and log.stat().st_size:
                                break
                        if app.poll() is not None:
                            raise RuntimeError("Test view exited during startup")
                        time.sleep(0.1)
                    else:
                        raise RuntimeError("Test window did not produce a frame")
                    time.sleep(args.warmup)
                    for _ in range(args.runs):
                        if not args.list_only:
                            measure(ui, hwnd, "Conversation", 0.63, 1, log, args.steps, args.hz, args.precision, args.input_hz)
                        measure(ui, hwnd, "Conversation list", 0.18, -1, log, args.steps, args.hz, args.precision, args.input_hz)
                finally:
                    if app.poll() is None:
                        app.terminate()
        finally:
            document.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
