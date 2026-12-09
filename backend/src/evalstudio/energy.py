"""GPU energy: sample NVML board power every 200 ms in a thread and integrate over time windows."""

from __future__ import annotations

import threading
import time


class EnergySampler:
    def __init__(self, interval_s: float = 0.2, device_index: int = 0, nvml=None):
        self.interval_s = interval_s
        self.device_index = device_index
        self._nvml = nvml
        self._handle = None
        self.available = False
        self.samples: list[tuple[float, float]] = []  # (monotonic seconds, watts)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> bool:
        try:
            if self._nvml is None:
                import pynvml as nvml  # nvidia-ml-py

                self._nvml = nvml
            self._nvml.nvmlInit()
            self._handle = self._nvml.nvmlDeviceGetHandleByIndex(self.device_index)
            self._nvml.nvmlDeviceGetPowerUsage(self._handle)
        except Exception:
            self.available = False
            return False
        self.available = True
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="nvml-power", daemon=True)
        self._thread.start()
        return True

    def _read(self) -> None:
        mw = self._nvml.nvmlDeviceGetPowerUsage(self._handle)
        self.samples.append((time.monotonic(), mw / 1000.0))

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self._read()
            except Exception:
                pass
            self._stop.wait(self.interval_s)

    def stop(self) -> None:
        if self._thread is not None:
            self._stop.set()
            self._thread.join(timeout=2)
            self._thread = None
            try:
                self._read()
            except Exception:
                pass
            try:
                self._nvml.nvmlShutdown()
            except Exception:
                pass

    def energy_wh(self, windows: list[tuple[float, float]]) -> float | None:
        """Trapezoid-integrate power over the given (start, end) monotonic windows."""
        if not self.available or not self.samples:
            return None
        return energy_wh_from_samples(self.samples, windows)


def energy_wh_from_samples(
    samples: list[tuple[float, float]], windows: list[tuple[float, float]]
) -> float:
    joules = 0.0
    for w0, w1 in windows:
        if w1 <= w0:
            continue
        pts = [(t, p) for t, p in samples]
        if not pts:
            continue
        # clip the piecewise-linear power curve to [w0, w1]
        for (t_a, p_a), (t_b, p_b) in zip(pts, pts[1:], strict=False):
            lo, hi = max(t_a, w0), min(t_b, w1)
            if hi <= lo or t_b == t_a:
                continue
            slope = (p_b - p_a) / (t_b - t_a)
            p_lo = p_a + slope * (lo - t_a)
            p_hi = p_a + slope * (hi - t_a)
            joules += (p_lo + p_hi) / 2 * (hi - lo)
        # samples don't cover the window edges: extend with the nearest value
        if w0 < pts[0][0]:
            joules += pts[0][1] * (min(pts[0][0], w1) - w0)
        if w1 > pts[-1][0]:
            joules += pts[-1][1] * (w1 - max(pts[-1][0], w0))
    return joules / 3600.0
