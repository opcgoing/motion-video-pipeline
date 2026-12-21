#!/usr/bin/env python3
"""把 build/frames 的 PNG 序列和可选音轨封装成 output/final_video.mp4。

时长优先读 meta.totalDurationSec，也接受旧字段 meta.durationSec。
旁白查找：meta.audioSource、旧字段 meta.voiceover、assets/voiceover.*、build/voiceover.*。
BGM 查找：meta.bgm、assets/bgm.*。扩展名接受 mp3/wav/ogg/m4a/aac/flac。
音效读取 sfxCues[].type 或旧字段 sfxCues[].id，先找同名文件，再按别名落到 whoosh/pop/tick。
字幕不在这里封装；画面上的字幕应已画进 scene.html。
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path


AUDIO_EXTS = [".wav", ".mp3", ".ogg", ".m4a", ".aac", ".flac"]

# 分镜 cue 没有同名文件时，才落到这三份占位音效。同名文件始终优先。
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


def run_cmd(cmd: list[str], capture: bool = False) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        check=True,
        text=True,
        capture_output=capture,
    )


def check_binaries() -> None:
    for tool in ("ffmpeg", "ffprobe"):
        if shutil.which(tool) is None:
            print(f"[compose_mp4] 错误: 未在 PATH 中找到 {tool}，请先安装并配置环境变量。")
            sys.exit(1)


def probe_duration(media_path: Path) -> float | None:
    try:
        res = run_cmd(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(media_path),
            ],
            capture=True,
        )
        val = float(res.stdout.strip())
        return val if val > 0 else None
    except Exception:
        return None


def resolve_explicit(project_dir: Path, value) -> Path | None:
    if not isinstance(value, str) or not value.strip():
        return None
    path = Path(value.strip())
    return path if path.is_absolute() else project_dir / path


def first_existing(candidates: list[Path]) -> Path | None:
    seen: set[Path] = set()
    for cand in candidates:
        resolved = cand.resolve() if cand.exists() else cand
        if resolved in seen:
            continue
        seen.add(resolved)
        if cand.exists() and cand.is_file() and cand.stat().st_size > 0:
            return cand
    return None


def stem_candidates(folder: Path, stem: str) -> list[Path]:
    return [folder / f"{stem}{ext}" for ext in AUDIO_EXTS]


def resolve_voiceover(project_dir: Path, meta: dict) -> Path | None:
    candidates: list[Path] = []
    for key in ("audioSource", "voiceover"):
        pointed = resolve_explicit(project_dir, meta.get(key))
        if pointed is not None:
            candidates.append(pointed)
    candidates.extend(stem_candidates(project_dir / "assets", "voiceover"))
    candidates.extend(stem_candidates(project_dir / "build", "voiceover"))
    return first_existing(candidates)


def resolve_bgm(project_dir: Path, meta: dict) -> Path | None:
    candidates: list[Path] = []
    pointed = resolve_explicit(project_dir, meta.get("bgm"))
    if pointed is not None:
        candidates.append(pointed)
    candidates.extend(stem_candidates(project_dir / "assets", "bgm"))
    return first_existing(candidates)


def sfx_dirs(project_dir: Path) -> list[Path]:
    found: list[Path] = []
    for folder in (project_dir / "sfx", project_dir / "assets" / "sfx"):
        if folder.is_dir():
            found.append(folder)
    return found


def resolve_sfx_file(sfx_folders: list[Path], cue_name: str) -> Path | None:
    if not sfx_folders or not cue_name:
        return None
    names = [cue_name]
    alias = SFX_ALIASES.get(cue_name)
    if alias and alias not in names:
        names.append(alias)
    raw = Path(cue_name)
    for folder in sfx_folders:
        if raw.suffix.lower() in AUDIO_EXTS:
            direct = folder / raw.name
            if direct.exists() and direct.is_file():
                return direct
        for name in names:
            for ext in AUDIO_EXTS:
                cand = folder / f"{name}{ext}"
                if cand.exists() and cand.is_file():
                    return cand
    return None


def cue_name(cue: dict) -> str:
    for key in ("type", "id"):
        value = cue.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def collect_sfx_events(project_dir: Path, storyboard: dict, total_duration: float) -> list[tuple[Path, float, float]]:
    folders = sfx_dirs(project_dir)
    events: list[tuple[Path, float, float]] = []
    for scene in storyboard.get("scenes", []):
        if not isinstance(scene, dict):
            continue
        cues = scene.get("sfxCues") or []
        for cue in cues:
            if not isinstance(cue, dict):
                continue
            name = cue_name(cue)
            at_sec = cue.get("atSec")
            if at_sec is None:
                continue
            try:
                at_val = float(at_sec)
            except (TypeError, ValueError):
                continue
            if at_val < 0 or at_val >= total_duration:
                continue
            sfx_path = resolve_sfx_file(folders, name)
            if sfx_path is None:
                if name:
                    print(f"[compose_mp4] 跳过音效 {name}（sfx/ 与 assets/sfx/ 都没有）")
                continue
            vol = cue.get("volume", 0.6)
            try:
                vol_val = max(0.0, min(2.0, float(vol)))
            except (TypeError, ValueError):
                vol_val = 0.6
            events.append((sfx_path, at_val, vol_val))
    return events


def read_duration(meta: dict) -> float:
    for key in ("totalDurationSec", "durationSec"):
        value = meta.get(key)
        if value is None or value == "":
            continue
        try:
            duration = float(value)
        except (TypeError, ValueError):
            continue
        if duration > 0:
            return duration
    return 0.0


def main() -> None:
    parser = argparse.ArgumentParser(description="将渲染帧序列与音轨合成为最终 MP4")
    parser.add_argument("--project-dir", "--root", dest="project_dir", default=".", help="项目根目录路径")
    args = parser.parse_args()

    check_binaries()

    project_dir = Path(args.project_dir).resolve()
    storyboard_path = project_dir / "build" / "storyboard.json"
    frames_dir = project_dir / "build" / "frames"
    output_dir = project_dir / "output"
    output_mp4 = output_dir / "final_video.mp4"

    if not storyboard_path.exists():
        print(f"[compose_mp4] 错误: 未找到 {storyboard_path}")
        sys.exit(1)

    storyboard = json.loads(storyboard_path.read_text(encoding="utf-8"))
    meta = storyboard.get("meta", {})
    fps = int(meta.get("fps") or 60)
    total_duration = read_duration(meta)

    png_files = sorted(frames_dir.glob("frame_*.png"))
    if not png_files:
        print(f"[compose_mp4] 错误: {frames_dir} 下没有找到 frame_*.png")
        sys.exit(1)

    if total_duration <= 0:
        total_duration = len(png_files) / float(fps)

    # 确定帧文件名模式（如 frame_%06d.png）
    sample_stem = png_files[0].stem  # e.g. frame_000001
    num_part = sample_stem.split("_")[-1]
    pattern = frames_dir / f"frame_%0{len(num_part)}d.png"
    start_number = int(num_part)

    voice_path = resolve_voiceover(project_dir, meta)
    bgm_path = resolve_bgm(project_dir, meta)
    has_bgm = bgm_path is not None
    sfx_events = collect_sfx_events(project_dir, storyboard, total_duration)

    if voice_path:
        v_dur = probe_duration(voice_path)
        if v_dur and v_dur > total_duration:
            total_duration = v_dur

    output_dir.mkdir(parents=True, exist_ok=True)

    cmd: list[str] = [
        "ffmpeg",
        "-y",
        "-framerate",
        str(fps),
        "-start_number",
        str(start_number),
        "-i",
        str(pattern),
    ]

    inputs_meta: list[tuple[str, int]] = []  # (kind, input_index)
    next_idx = 1

    if voice_path:
        cmd.extend(["-i", str(voice_path)])
        inputs_meta.append(("voice", next_idx))
        next_idx += 1

    if has_bgm:
        cmd.extend(["-stream_loop", "-1", "-i", str(bgm_path)])
        inputs_meta.append(("bgm", next_idx))
        next_idx += 1

    for sfx_path, _, _ in sfx_events:
        cmd.extend(["-i", str(sfx_path)])
        inputs_meta.append(("sfx", next_idx))
        next_idx += 1

    has_any_audio = len(inputs_meta) > 0

    if has_any_audio:
        filter_parts: list[str] = []
        mix_labels: list[str] = []

        voice_idx = next((idx for kind, idx in inputs_meta if kind == "voice"), None)
        bgm_idx = next((idx for kind, idx in inputs_meta if kind == "bgm"), None)
        sfx_indices = [idx for kind, idx in inputs_meta if kind == "sfx"]

        if voice_idx is not None:
            # sidechaincompress 会吃掉旁白轨，混音前先拆成两路。
            if bgm_idx is not None:
                filter_parts.append(
                    f"[{voice_idx}:a]aresample=48000,apad,atrim=0:{total_duration:.3f},asetpts=PTS-STARTPTS,asplit=2[v_mix][v_sc]"
                )
                mix_labels.append("[v_mix]")
            else:
                filter_parts.append(
                    f"[{voice_idx}:a]aresample=48000,apad,atrim=0:{total_duration:.3f},asetpts=PTS-STARTPTS[v_clean]"
                )
                mix_labels.append("[v_clean]")

        if bgm_idx is not None:
            if voice_idx is not None:
                # 有人声时自动压低背景音乐音量（sidechaincompress），无声段落保持适中底噪
                filter_parts.append(
                    f"[{bgm_idx}:a]aresample=48000,atrim=0:{total_duration:.3f},asetpts=PTS-STARTPTS,volume=0.22[bgm_raw]"
                )
                filter_parts.append(
                    "[bgm_raw][v_sc]sidechaincompress=threshold=0.03:ratio=6:attack=50:release=300:makeup=1[bgm_ducked]"
                )
                mix_labels.append("[bgm_ducked]")
            else:
                filter_parts.append(
                    f"[{bgm_idx}:a]aresample=48000,atrim=0:{total_duration:.3f},asetpts=PTS-STARTPTS,volume=0.35[bgm_only]"
                )
                mix_labels.append("[bgm_only]")

        for i, (sfx_idx, (_, at_sec, vol_val)) in enumerate(zip(sfx_indices, sfx_events)):
            delay_ms = max(0, int(round(at_sec * 1000)))
            lbl = f"[sfx_{i}]"
            filter_parts.append(
                f"[{sfx_idx}:a]aresample=48000,volume={vol_val:.3f},adelay={delay_ms}|{delay_ms},apad,atrim=0:{total_duration:.3f},asetpts=PTS-STARTPTS{lbl}"
            )
            mix_labels.append(lbl)

        if len(mix_labels) == 1:
            only_lbl = mix_labels[0]
            filter_parts.append(f"{only_lbl}anull[a_out]")
        else:
            joined = "".join(mix_labels)
            filter_parts.append(
                f"{joined}amix=inputs={len(mix_labels)}:duration=first:normalize=0,alimiter=limit=0.95[a_out]"
            )

        cmd.extend([
            "-filter_complex",
            ";".join(filter_parts),
            "-map",
            "0:v:0",
            "-map",
            "[a_out]",
        ])
    else:
        cmd.extend(["-map", "0:v:0"])

    cmd.extend([
        "-t",
        f"{total_duration:.3f}",
        "-vf",
        "scale=trunc(iw/2)*2:trunc(ih/2)*2",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "18",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
    ])

    if has_any_audio:
        cmd.extend(["-c:a", "aac", "-b:a", "192k", "-ar", "48000"])

    cmd.append(str(output_mp4))

    print(
        f"[compose_mp4] 开始合成: 旁白={'有' if voice_path else '无'}, "
        f"BGM={'有' if has_bgm else '无'}, 音效数={len(sfx_events)}, 时长={total_duration:.2f}s"
    )
    run_cmd(cmd)
    print(f"[compose_mp4] 成片已导出: {output_mp4}")


if __name__ == "__main__":
    main()
