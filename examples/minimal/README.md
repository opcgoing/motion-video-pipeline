# 最小示例

这里只有交接单、分镜 JSON 和一份能跑的 `scene.html`，用来看目录里每种文件长什么样。没有成片，没有旁白，没有真实产品素材。主题是虚构的管线说明，时长故意只有 8 秒。

正式开拍不要在这个目录里改脚本。回到仓库根目录，先按需要跑 `github-video-prep`，或把 `templates/brief.md` 复制成 `brief.md`，素材放进根目录的 `assets/`。

## 和正式项目的对应关系

| 本目录 | 正式项目里的位置 |
| --- | --- |
| `brief.md` | 根目录 `brief.md` |
| `storyboard.json` | `build/storyboard.json`（上游可先写初稿，下游在阶段一校准） |
| `scene.html` | `build/scene.html`（确认分镜后由 Agent 写出） |
| `assets/` | 根目录 `assets/` |

`scene.html` 实现了 `window.renderAt(timeSec)`。页面里的秒数和同目录 `storyboard.json` 对齐。它只证明截帧契约，不是风格样板；正式片子仍要按技能里的防 PPT 规则重新设计。

## 分镜里脚本会读的字段

- `meta.width`、`meta.height`、`meta.fps`：画布与时间，必须是正数。
- `meta.totalDurationSec`：总时长。本示例仍写旧字段 `meta.durationSec`，脚本两种都接受。
- `meta.audioSource` 或旧字段 `meta.voiceover`、`meta.bgm`：可选。不填时分别找 `assets/voiceover.*`、`build/voiceover.*` 和 `assets/bgm.*`。
- `scenes[].startSec` / `endSec`：首尾相接。
- `scenes[].assets`：只用 `assets/` 里真实存在、且不是 `ref_` 前缀的文件。
- `scenes[].fallbackVisual`：素材缺失时的代码画面。
- `scenes[].sfxCues[].type` 或旧字段 `sfxCues[].id`，以及 `atSec`：音效触发点。
- `scenes[].subtitles`：烧录在画面上的字幕。底部 20% 留给平台按钮。
- `scenes[].subshots`：可选。超过 4 秒的镜头用它拆焦点。

## 想试跑这一页

8 秒、1080×1920、24 fps 会截 192 帧，耗时和磁盘都不小。确认机器上有 Node、ffmpeg 和 Playwright Chromium 之后：

```bash
mkdir -p build
cp examples/minimal/storyboard.json build/storyboard.json
cp examples/minimal/scene.html build/scene.html
npm install
npx playwright install chromium
node scripts/render_frames.js
python3 scripts/compose_mp4.py
```

成片在 `output/final_video.mp4`。这两处目录已被 `.gitignore` 排除。
