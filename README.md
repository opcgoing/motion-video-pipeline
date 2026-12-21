# motion-video-pipeline

一套给 Agent 用的技能，加上可复用的截帧和合成脚本，用来做高质量动效短片。**不使用生成式视频模型。**

完整流程分成四步：上游筹备、下游分镜与动效页、逐帧截图、混音封装。Agent 先按 `github-video-prep` 把 GitHub 项目或口述资料整理成 `brief.md`、`assets/script.txt` 和分镜初稿，再按 `motion-video-pipeline` 校准 `build/storyboard.json`，写出确定性的 HTML5 页面（内联 SVG、CSS、Canvas 或 GSAP）。页面必须提供 `window.renderAt(timeSec)`。无头浏览器按 `1/fps` 截成 PNG 序列，ffmpeg 混音后得到 `output/final_video.mp4`。

这不是一键成片的网站，也不是视频生成模型。要真正跑出一部片子，机器上需要 Node.js、ffmpeg、Playwright Chromium（或本机 Chrome / Chromium），以及一个能执行本技能、能跑命令的 Agent（Cursor、Claude Code 或同类工具）。把这套文件贴进任意聊天机器人，并不会渲染出成片。

## 四步工作流

| 顺序 | 组件 | 角色 | 什么时候触发 | 输入 → 输出 |
| --- | --- | --- | --- | --- |
| 1 | `github-video-prep` | 策划与编剧 | 新建项目、丢入 GitHub 链接时 | GitHub 链接/资料 → `brief.md`、`assets/script.txt`、`build/storyboard.json` 初稿 |
| 2 | `motion-video-pipeline` | 导演与前端动效师 | 筹备包就绪、素材放进 `assets/` 后 | `brief.md` + `assets/` → 校准版 `storyboard.json`、`build/scene.html`、`build/subtitles.srt` |
| 3 | `scripts/render_frames.js` | 定格拍图机 | `scene.html` 生成后自动运行 | `build/scene.html` + `storyboard.json` → `build/frames/frame_*.png` |
| 4 | `scripts/compose_mp4.py` | 后期混音与打包机 | 帧序列截取完成后自动运行 | `build/frames/*.png` + 旁白 / BGM / `sfx/` → `output/final_video.mp4` |

素材全是可选项。缺哪项，Agent 都按技能里的规则兜底，不会因为少一张图就停机。没有 `brief.md` 时，从当前对话提取主题、卖点和规格。没有正片图片或视频时，改走纯代码画面。默认先出分镜、等你确认，再渲染；若 `brief.md` 写明「无需确认、直接出片」，可以跳过等待。

## 每次做视频，按这四步走

1. **上游筹备（可选，但新建 GitHub 项目片时建议先做）**

   对 Agent 说项目链接或资料，让它按 `github-video-prep` 写出：

   - `brief.md`
   - `assets/script.txt`
   - `build/storyboard.json` 初稿

   筹备完成后，按清单把截图、录屏和配音放进 `assets/`。不放也可以，下游会用代码画面兜底。

2. **准备素材，放进 `assets/`**
   - 正片画面按顺序编号：`01_cover.png`、`02_demo.mp4`、`logo.png`
   - 可选风格参考，固定命名为 `ref_style.mp4`（建议 5–15 秒）。Agent 只学节奏、配色、版式和转场，**不会把 `ref_style.*` 剪进正片**
   - 可选已有配音：`voiceover.mp3`，强烈建议同时放逐字稿 `script.txt`，字幕按原文，不改写
   - 可选背景音乐：`bgm.mp3`

   如果跳过上游筹备，也可以自己复制交接单：

   ```bash
   cp templates/brief.md brief.md
   ```

3. **下游分镜与动效页**

   对 Agent 说一句话：

   > 按 `motion-video-pipeline` 处理当前目录，先给我看分镜表。

   扫一眼分镜表，确认旁白长短和素材编号没有对错，回复「确认，直接导出 MP4」。Agent 会校准 `build/storyboard.json`，写出 `build/scene.html` 和 `build/subtitles.srt`。字幕画在页面上；SRT 只供校对，合成时不会再封进 MP4。

4. **截帧并封装**

   ```bash
   npm run render    # node scripts/render_frames.js
   npm run compose   # python3 scripts/compose_mp4.py
   ```

   也可以一条跑完：`npm run film`。成片在 `output/final_video.mp4`。

## 安装技能

技能正文在：

- [`skills/github-video-prep/SKILL.md`](skills/github-video-prep/SKILL.md)：上游策划与编剧
- [`skills/motion-video-pipeline/SKILL.md`](skills/motion-video-pipeline/SKILL.md)：下游分镜、动效和出片

安装一次即可，不必每支片子复制一份。

### Cursor

本仓库已经放了相同内容：

- `.cursor/skills/github-video-prep/SKILL.md`
- `.cursor/skills/motion-video-pipeline/SKILL.md`

在本仓库根目录里开 Agent，可以直接使用。若要给别的项目或所有项目用，把整个目录复制过去：

- 某个项目：`<项目>/.cursor/skills/github-video-prep/` 与 `<项目>/.cursor/skills/motion-video-pipeline/`
- 个人技能：`~/.cursor/skills/github-video-prep/` 与 `~/.cursor/skills/motion-video-pipeline/`

复制来源用 `skills/` 下对应目录，不要只复制半份说明。

### Claude Code

把 `skills/github-video-prep/` 和 `skills/motion-video-pipeline/` 复制到：

- 某个项目：`<项目>/.claude/skills/<skill-name>/`
- 个人技能：`~/.claude/skills/<skill-name>/`

### 其他 Agent

任何能读取本地技能文件、并且能在项目目录里执行命令的 Agent，都可以用这两份 `SKILL.md`。把它们放进该 Agent 约定的 skills 目录即可。不能执行命令、也不能启动浏览器的纯聊天窗口，读得懂流程，但产不出 MP4。

## 环境

| 依赖 | 用途 |
| --- | --- |
| Node.js 18 或更新 | 跑 `scripts/render_frames.js` |
| Playwright，以及它安装的 Chromium | 无头截帧。也可用本机 Chrome / Chromium，必要时设置 `CHROME_PATH` |
| ffmpeg，且带 `libx264` 与 `aac` | 解码音轨、编码成片 |
| Python 3.9 或更新 | 跑 `scripts/compose_mp4.py` |
| 一种中文字体 | 画面里的中文。Noto Sans CJK、思源黑体、文泉驿微米黑、苹方、微软雅黑都可以 |

```bash
npm install
npx playwright install chromium
```

截帧脚本用 Playwright 打开 `build/scene.html`，并只在 `127.0.0.1` 上起一个静态服务。页面引用的图片、字体、JSON、GSAP 请放在项目目录内，用相对路径加载。`file://` 下 `fetch()` 读不到这些相对资源，所以不走本地文件协议。截帧时不要依赖外网 CDN。

## 目录

克隆下来的仓库就是一支片子的工作目录。

```text
motion-video-pipeline/
├── brief.md            # 你填写，或由 github-video-prep 生成
├── assets/             # 你放置，全可选。上游会写入 script.txt
├── sfx/                # 可选音效。仓库带三份合成占位音
├── scripts/            # 全项目通用的截帧与合成脚本
├── skills/             # 上游与下游技能规范正文
├── templates/brief.md  # 空白交接单
├── examples/minimal/   # 只有 JSON 形状和一份最小页面，没有成片
├── build/              # Agent 生成：分镜、动效网页、字幕、帧序列。不入库
└── output/             # Agent 生成：final_video.mp4。不入库
```

`assets/` 里建议这样命名：

| 文件 | 作用 |
| --- | --- |
| `01_*.png` / `02_*.mp4` | 正片画面，按编号进分镜 |
| `logo.png` | 角标。没有就跳过 |
| `ref_style.mp4` | 只作风格参考，禁止剪入成片 |
| `voiceover.mp3` | 旁白。也接受 wav、m4a、aac、ogg、flac |
| `script.txt` | 逐字稿。有旁白又有逐字稿时，字幕必须用原文 |
| `bgm.mp3` | 背景音乐。有旁白时做 sidechain ducking |

没有配音工具时，Agent 做纯动效加字幕，不会假装已经生成了 `voiceover.mp3`。有可用 TTS、且交接单要求旁白时，才把配音写到 `build/voiceover.mp3`，并按实际时长回填时间轴。

## 出片时实际发生的事

上游只负责筹备包。下游阶段一只写或校准 `build/storyboard.json` 并给你看简表。画面、字幕、音效触发和旁白共用这一份秒级时间轴，各幕首尾相接（`scene[i].endSec === scene[i+1].startSec`）。

你确认后进入阶段二：

1. 生成 `build/scene.html`。所有位移、缓动、视频 seek 和字幕高亮都由 `window.renderAt(timeSec)` 决定。同一时间点必须得到同一帧。
2. 写出 `build/subtitles.srt` 供校对。字幕画在页面上，合成脚本不会再把 SRT 封进 MP4。字幕避开画面底部 20%。
3. 截帧并封装。

第 `i` 帧的时间是 `i / fps`，文件名是 `build/frames/frame_000001.png` 起。分辨率、帧率和时长来自分镜的 `meta.width`、`meta.height`、`meta.fps`，以及 `meta.totalDurationSec`。旧示例里的 `meta.durationSec` 仍然有效。旁白可读 `meta.audioSource` 或旧字段 `meta.voiceover`；BGM 可读 `meta.bgm`。都不写时，分别找 `assets/voiceover.*`、`build/voiceover.*` 和 `assets/bgm.*`。

成片编码固定为：

- 视频 `libx264`、`yuv420p`、CRF 18、`preset medium`、`+faststart`
- 存在音轨时，音频 AAC 192 kbps
- 有旁白且有 BGM 时，人声变大就压低 BGM（sidechain ducking）
- 没有任何音轨时只出画面

音效文件怎么对应分镜，见 [`sfx/README.md`](sfx/README.md)。分镜里写 `sfxCues[].type` 或旧字段 `sfxCues[].id` 都可以。缺的那几条跳过，其余音轨照常混。

调试时可给截帧脚本加 `--project-dir`、`--concurrency`。正式出片以分镜为准。

## 示例

[`examples/minimal/`](examples/minimal/) 是一个 8 秒、无素材、无旁白的虚构交接说明，用来看 `brief.md`、`storyboard.json` 和 `window.renderAt` 的形状。那里没有大文件，也不是风格样板。它仍使用旧字段 `meta.durationSec`、`meta.voiceover`、`meta.bgm` 和 `sfxCues[].id`，用来确认升级后的脚本还能跑旧分镜。

## 局限

- 产不出实拍镜头。画面来自你放进 `assets/` 的文件，以及 Agent 写的代码动效。
- 逐帧截图慢，也吃磁盘。1080×1920、24 fps、60 秒大约是 1440 张 PNG。
- 单镜头不能干站超过 3.5 秒；更长的段落要拆子镜头，或用虚拟摄像机持续推拉。这是技能里的硬规则，用来避免做成翻页 PPT。
- 渲染机没有中文字体时，字幕会是方框。
- 宽或高若是奇数，为了 `yuv420p` 会被裁成偶数。
- 本仓库不包含任何一支真实成片、旁白或第三方画面。

## 参与贡献

生产规则以 `skills/github-video-prep/SKILL.md` 和 `skills/motion-video-pipeline/SKILL.md` 为准。`.cursor/skills/` 下的同名副本必须与它们保持字节级一致。改完运行：

```bash
npm run check:skill
```

改了截帧或合成脚本，用 `examples/minimal/` 里的页面做一次短试跑，确认仍能得到 `output/final_video.mp4`。

请不要提交 `build/`、`output/`、`node_modules/`、`.venv/`、帧序列、成片，或你没有权发布的素材和音效。占位音效用 `python3 scripts/make_placeholder_sfx.py` 重新生成，并在 `sfx/README.md` 里说明它是合成的。

## 许可与作者

[MIT License](LICENSE)。Copyright (c) 2026 opcgoing.

作者：opcgoing（@bigwhiteleo） · https://opcgoing.com

建议的 GitHub 仓库名：`motion-video-pipeline`。
