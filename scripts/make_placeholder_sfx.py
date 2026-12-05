#!/usr/bin/env python3
"""生成 sfx/ 下三份原创占位音效。

这些不是成品音效，也不是从任何音效库采样的。全部用确定性公式合成，
方便没有素材时听见触发点。正式片子请换成你有权发布的文件，文件名保持不变即可。

  whoosh.wav  0.40s  噪声下滑扫频
  pop.wav     0.12s  520 Hz 衰减正弦
  tick.wav    0.045s 1760 Hz 短促正弦

用法：python3 scripts/make_placeholder_sfx.py
"""

from __future__ import annotations

import math
import struct
import wave
from pathlib import Path

SR = 44100


def lcg(seed: int):
    state = seed & 0xFFFFFFFF

    def nxt() -> float:
        nonlocal state
        state = (1664525 * state + 1013904223) & 0xFFFFFFFF
        return (state / 0xFFFFFFFF) * 2.0 - 1.0

    return nxt


def envelope(i: int, n: int, fade: int = 220) -> float:
    if i < fade:
        edge = i / fade
    elif i > n - fade:
        edge = max(0.0, (n - i) / fade)
    else:
        edge = 1.0
    return edge


def synth_whoosh() -> list[float]:
    n = int(0.40 * SR)
    noise = lcg(0x5105)
    samples = []
    low = 0.0
    for i in range(n):
        t = i / SR
        u = i / (n - 1)
        amp = math.exp(-3.2 * u) * (1.0 - u)
        cutoff = 0.45 - 0.38 * u
        white = noise()
        low += cutoff * (white - low)
        sweep = math.sin(2 * math.pi * (880 * (1 - u) + 160 * u) * t)
        samples.append((low * 0.85 + sweep * 0.22) * amp * envelope(i, n))
    return samples


def synth_pop() -> list[float]:
    n = int(0.12 * SR)
    noise = lcg(0x90D)
    samples = []
    for i in range(n):
        t = i / SR
        click = noise() * math.exp(-t * 90.0) * (1.0 if t < 0.012 else 0.0)
        body = math.sin(2 * math.pi * 520.0 * t) * math.exp(-t * 28.0)
        samples.append((body * 0.9 + click * 0.35) * envelope(i, n, fade=80))
    return samples


def synth_tick() -> list[float]:
    n = int(0.045 * SR)
    samples = []
    for i in range(n):
        t = i / SR
        body = math.sin(2 * math.pi * 1760.0 * t) * math.exp(-t * 86.0)
        samples.append(body * envelope(i, n, fade=40))
    return samples


def normalize(samples: list[float], peak: float = 0.8) -> list[float]:
    hot = max(abs(x) for x in samples) or 1.0
    gain = peak / hot
    return [x * gain for x in samples]


def write_wav(path: Path, samples: list[float]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(SR)
        frames = b"".join(
            struct.pack("<h", max(-32767, min(32767, int(x * 32767.0))))
            for x in samples
        )
        handle.writeframes(frames)


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    out_dir = root / "sfx"
    tones = {
        "whoosh.wav": synth_whoosh(),
        "pop.wav": synth_pop(),
        "tick.wav": synth_tick(),
    }
    for name, samples in tones.items():
        path = out_dir / name
        write_wav(path, normalize(samples))
        print(f"wrote {path} {len(samples) / SR:.3f}s")


if __name__ == "__main__":
    main()
