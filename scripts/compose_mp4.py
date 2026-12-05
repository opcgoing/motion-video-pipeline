#!/usr/bin/env python3
"""把 build/frames 的 PNG 序列和可选音轨封装成 output/final_video.mp4。

用法：
  python3 scripts/compose_mp4.py
  python3 scripts/compose_mp4.py --storyboard build/storyboard.json --frames build/frames --output output/final_video.mp4

读取 build/storyboard.json 的 meta.fps。画面时长以实际帧数 / fps 为准。
旁白默认 assets/voiceover.mp3，BGM 默认 assets/bgm.mp3（也接受 wav/m4a/aac/ogg/flac）。
meta.voiceover / meta.bgm 可改成相对或绝对路径。
音效优先 sfx/<id>.wav，其次 assets/sfx/。同名文件优先；否则按 sfx/README.md 的别名
落到 whoosh / pop / tick。缺失的音轨跳过，不中断。

有旁白且有 BGM 时对 BGM 做 sidechain ducking（人声大时压低背景）。
没有任何音轨时只编码视频。

视频：libx264、yuv420p、CRF 18、preset medium、+faststart。
有音轨时：AAC 192k。
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import wave
from pathlib import Path

try:
    import numpy as np
except ImportError:
    print("缺少 numpy。请运行：python3 -m pip install -r requirements.txt", file=sys.stderr)
    raise SystemExit(1)

SR = 44100
AUDIO_EXTS = (".wav", ".mp3", ".m4a", ".aac", ".ogg", ".flac")
FRAME_RE = re.compile(r"^frame_(\d+)\.png$")

# 分镜 cue id 没有同名文件时，才落到这三份占位音效。同名文件始终优先。
SFX_ALIASES = {
    "whoosh": "whoosh",
    "whoosh_in": "whoosh",
    "share_whoosh": "whoosh",
    "swipe": "whoosh",
    "pop": "pop",
    "like_pop": "pop",
    "click_soft": "pop",
    "coin_soft": "pop",
    "tick": "tick",
    "ui_tick": "tick",
    "keyboard_tap": "tick",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="将逐帧 PNG 与音轨封装为 MP4")
    parser.add_argument("--root", type=Path, default=None, help="项目根目录，默认是脚本的上一级")
    parser.add_argument("--storyboard", type=Path, default=None, help="分镜 JSON")
    parser.add_argument("--frames", type=Path, default=None, help="PNG 帧目录")
    parser.add_argument("--output", type=Path, default=None, help="成片路径")
    return parser.parse_args()


def die(message: str) -> None:
    print(message, file=sys.stderr)
    raise SystemExit(1)


def load_storyboard(path: Path) -> dict:
    if not path.is_file():
        die(f"找不到分镜：{path}\n请先完成阶段一，写出 build/storyboard.json。")
    text = path.read_text(encoding="utf-8-sig")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        die(f"分镜不是合法 JSON：{path}\n{exc}")
    if not isinstance(data, dict) or not isinstance(data.get("meta"), dict):
        die(f"分镜缺少 meta：{path}")
    return data


def require_ffmpeg() -> None:
    if shutil.which("ffmpeg") is None:
        die("找不到 ffmpeg。请先安装 ffmpeg，并确认它在 PATH 里。")


def load_wav_mono(path: Path, sr: int = SR) -> np.ndarray:
    try:
        raw = subprocess.check_output(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                str(path),
                "-ac",
                "1",
                "-ar",
                str(sr),
                "-f",
                "f32le",
                "-",
            ],
            stderr=subprocess.PIPE,
        )
    except subprocess.CalledProcessError as exc:
        err = exc.stderr.decode("utf-8", errors="replace").strip()
        die(f"无法解码音频：{path}\n{err}")
    if not raw:
        return np.zeros(0, dtype=np.float32)
    return np.frombuffer(raw, dtype=np.float32).copy()


def fit(samples: np.ndarray, n: int) -> np.ndarray:
    if samples.size < n:
        return np.pad(samples, (0, n - samples.size))
    return samples[:n]


def sidechain_duck(voice: np.ndarray, sr: int) -> np.ndarray:
    """人声包络越大，BGM 增益越低。攻击较快，释放较慢。"""
    win = max(1, int(0.02 * sr))
    env = np.abs(voice)
    kernel = np.ones(win, dtype=np.float32) / float(win)
    smooth = np.convolve(env, kernel, mode="same")
    peak = float(smooth.max()) + 1e-6
    duck = np.clip(1.0 - (smooth / peak) * 0.85, 0.12, 1.0).astype(np.float32)
    for i in range(1, duck.shape[0]):
        if duck[i] < duck[i - 1]:
            duck[i] = duck[i - 1] * 0.7 + duck[i] * 0.3
        else:
            duck[i] = duck[i - 1] * 0.95 + duck[i] * 0.05
    return duck


def resolve_explicit(root: Path, value) -> Path | None:
    if value is None or value == "":
        return None
    path = Path(str(value))
    if not path.is_absolute():
        path = root / path
    return path


def find_by_stem(folder: Path, stem: str) -> Path | None:
    if not folder.is_dir():
        return None
    for ext in AUDIO_EXTS:
        candidate = folder / f"{stem}{ext}"
        if candidate.is_file():
            return candidate
    return None


def resolve_bed(root: Path, explicit, default_stem: str) -> Path | None:
    pointed = resolve_explicit(root, explicit)
    if pointed is not None:
        if pointed.is_file():
            return pointed
        print(f"警告：指定的音频不存在，跳过 {pointed}")
        return None
    return find_by_stem(root / "assets", default_stem)


def sfx_dirs(root: Path) -> list[Path]:
    found = []
    for folder in (root / "sfx", root / "assets" / "sfx"):
        if folder.is_dir():
            found.append(folder)
    return found


def find_sfx(folders: list[Path], cue_id: str) -> Path | None:
    names = [cue_id]
    alias = SFX_ALIASES.get(cue_id)
    if alias and alias not in names:
        names.append(alias)
    for name in names:
        for folder in folders:
            hit = find_by_stem(folder, name)
            if hit is not None:
                return hit
    return None


def collect_frames(frames_dir: Path) -> tuple[int, int]:
    if not frames_dir.is_dir():
        die(f"找不到帧目录：{frames_dir}\n请先运行 node scripts/render_frames.js")
    found: list[tuple[int, str]] = []
    for entry in frames_dir.iterdir():
        match = FRAME_RE.match(entry.name)
        if match and entry.is_file():
            found.append((int(match.group(1)), entry.name))
    if not found:
        die(f"{frames_dir} 里没有 frame_#####.png。请先截帧。")
    found.sort()
    indexes = [item[0] for item in found]
    if indexes[0] != 0 or indexes != list(range(indexes[-1] + 1)):
        missing = [i for i in range(indexes[0], indexes[-1] + 1) if i not in set(indexes)]
        preview = ", ".join(str(i) for i in missing[:8])
        die(
            "帧序列必须从 frame_00000.png 连续编号。"
            f"当前范围 {indexes[0]}–{indexes[-1]}，缺失示例：{preview or '起点不是 0'}"
        )
    widths = {len(FRAME_RE.match(name).group(1)) for _, name in found}
    if len(widths) != 1:
        die(f"帧文件名位数不一致：{sorted(widths)}")
    return widths.pop(), len(found)


def warn_timeline(scenes: list, duration_hint: float | None) -> None:
    prev = None
    for scene in scenes:
        if not isinstance(scene, dict):
            continue
        try:
            start = float(scene.get("startSec", 0))
            end = float(scene.get("endSec", start))
        except (TypeError, ValueError):
            print(f"警告：分镜时间不是数字 {scene.get('id')}")
            continue
        if end < start:
            print(f"警告：分镜结束早于开始 {scene.get('id')}")
        if prev is not None and abs(start - prev) > 0.05:
            print(f"警告：分镜时间不连续 {prev:.3f} -> {start:.3f}（{scene.get('id')}）")
        prev = end
    if duration_hint is not None and prev is not None and abs(prev - duration_hint) > 0.08:
        print(f"警告：最后一幕结束于 {prev:.3f}s，meta.durationSec 为 {duration_hint:.3f}s")


def write_wav(path: Path, samples: np.ndarray, sr: int = SR) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = (np.clip(samples, -1, 1) * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sr)
        handle.writeframes(pcm.tobytes())


def encode(frames_dir: Path, pad: int, fps: float, out: Path, mix_path: Path | None) -> None:
    pattern = frames_dir / f"frame_%0{pad}d.png"
    cmd = [
        "ffmpeg",
        "-y",
        "-v",
        "error",
        "-framerate",
        f"{fps:g}",
        "-start_number",
        "0",
        "-i",
        str(pattern),
    ]
    if mix_path is not None:
        cmd += ["-i", str(mix_path)]
    cmd += [
        "-map",
        "0:v",
    ]
    if mix_path is not None:
        cmd += ["-map", "1:a"]
    cmd += [
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-crf",
        "18",
        "-preset",
        "medium",
        "-vf",
        "scale=trunc(iw/2)*2:trunc(ih/2)*2",
        "-movflags",
        "+faststart",
    ]
    if mix_path is not None:
        cmd += ["-c:a", "aac", "-b:a", "192k", "-shortest"]
    cmd.append(str(out))
    print("running", " ".join(cmd))
    try:
        subprocess.check_call(cmd)
    except subprocess.CalledProcessError:
        die("ffmpeg 封装失败。")


def main() -> None:
    args = parse_args()
    root = (args.root or Path(__file__).resolve().parent.parent).resolve()
    storyboard_path = (args.storyboard or (root / "build" / "storyboard.json")).resolve()
    frames_dir = (args.frames or (root / "build" / "frames")).resolve()
    out = (args.output or (root / "output" / "final_video.mp4")).resolve()

    require_ffmpeg()
    board = load_storyboard(storyboard_path)
    meta = board["meta"]
    try:
        fps = float(meta["fps"])
    except (KeyError, TypeError, ValueError):
        die("storyboard.meta.fps 必须是正数")
    if not np.isfinite(fps) or fps <= 0:
        die("storyboard.meta.fps 必须是正数")

    duration_hint = None
    if meta.get("durationSec") is not None:
        try:
            duration_hint = float(meta["durationSec"])
        except (TypeError, ValueError):
            print("警告：meta.durationSec 不是数字，将改用帧数 / fps")

    scenes = board.get("scenes") or []
    if not isinstance(scenes, list):
        die("storyboard.scenes 必须是数组")
    warn_timeline(scenes, duration_hint)

    pad, count = collect_frames(frames_dir)
    video_duration = count / fps
    if duration_hint is not None and abs(video_duration - duration_hint) > (1.5 / fps):
        print(
            f"警告：帧数对应 {video_duration:.3f}s，meta.durationSec 为 {duration_hint:.3f}s。"
            "音频按实际帧长对齐。"
        )

    n = int(round(video_duration * SR))
    if n < 1:
        die("音频采样长度为 0")

    voice_path = resolve_bed(root, meta.get("voiceover"), "voiceover")
    bgm_path = resolve_bed(root, meta.get("bgm"), "bgm")
    voice = load_wav_mono(voice_path) if voice_path else None
    bgm = load_wav_mono(bgm_path) if bgm_path else None
    if voice is not None and voice.size == 0:
        print(f"警告：旁白为空，跳过 {voice_path}")
        voice = None
    if bgm is not None and bgm.size == 0:
        print(f"警告：BGM 为空，跳过 {bgm_path}")
        bgm = None
    if voice is not None:
        voice = fit(voice, n)
    if bgm is not None:
        bgm = fit(bgm, n)

    mix = np.zeros(n, dtype=np.float32)
    used_audio = False
    if bgm is not None and voice is not None and float(np.max(np.abs(voice))) > 1e-4:
        mix += bgm * sidechain_duck(voice, SR) * np.float32(0.55)
        used_audio = True
        print(f"BGM {bgm_path} 已按旁白做 sidechain ducking")
    elif bgm is not None:
        mix += bgm * np.float32(0.35)
        used_audio = True
        print(f"BGM {bgm_path} 无有效旁白，固定增益 0.35，不做 ducking")

    folders = sfx_dirs(root)
    sfx_cache: dict[str, np.ndarray] = {}
    sfx_hits = 0
    sfx_misses = 0
    for scene in scenes:
        if not isinstance(scene, dict):
            continue
        for cue in scene.get("sfxCues") or []:
            if not isinstance(cue, dict) or "id" not in cue:
                continue
            cue_id = str(cue["id"])
            try:
                at = float(cue.get("atSec", scene.get("startSec", 0)))
            except (TypeError, ValueError):
                print(f"警告：音效时间无效，跳过 {cue_id}")
                continue
            wav = find_sfx(folders, cue_id)
            if wav is None:
                sfx_misses += 1
                print(f"跳过音效 {cue_id}（sfx/ 与 assets/sfx/ 都没有）")
                continue
            key = str(wav)
            if key not in sfx_cache:
                sfx_cache[key] = load_wav_mono(wav)
            clip = sfx_cache[key]
            if clip.size == 0:
                continue
            a0 = int(round(at * SR))
            if a0 >= n or a0 < 0:
                print(f"跳过音效 {cue_id}：触发点 {at:.3f}s 超出成片")
                continue
            a1 = min(n, a0 + clip.size)
            mix[a0:a1] += clip[: a1 - a0] * np.float32(0.55)
            sfx_hits += 1
            used_audio = True
    if sfx_hits or sfx_misses:
        print(f"音效命中 {sfx_hits}，跳过 {sfx_misses}")

    if voice is not None:
        mix += voice * np.float32(1.0)
        used_audio = True
        print(f"旁白 {voice_path}")

    out.parent.mkdir(parents=True, exist_ok=True)
    mix_path = None
    if used_audio and float(np.max(np.abs(mix))) > 1e-6:
        peak = float(np.max(np.abs(mix))) + 1e-9
        if peak > 0.98:
            mix = mix * np.float32(0.98 / peak)
            print(f"混音峰值 {peak:.3f}，已限幅到 0.98")
        mix_path = root / "build" / "mix.wav"
        write_wav(mix_path, mix, SR)
        print(f"混音已写入 {mix_path}，时长 {n / SR:.3f}s")
    else:
        print("没有可用音轨，只编码视频")

    encode(frames_dir, pad, fps, out, mix_path)
    print(f"OUT {out}")


if __name__ == "__main__":
    main()
