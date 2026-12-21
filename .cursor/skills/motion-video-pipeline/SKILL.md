---
name: motion-video-pipeline
description: 根据用户提供的交接单（brief.md）与素材目录（assets/），自动或参考样例匹配视觉动效风格，规划音画严格对齐的结构化分镜（storyboard.json），生成 HTML/SVG/Canvas 时间轴驱动的确定性 Motion 动效网页，并渲染导出高质量 MP4 成片。
---

# Motion 动效视频自动化制作工作流

## 1. 核心原则
- **时间轴为唯一真相源**：画面动效、字幕出现/高亮、音效触发点、旁白节奏共用同一套秒级时间轴（`storyboard.json`），严禁各轨道独立计时。
- **两段式执行门禁**：默认必须先输出【阶段一：分镜与音画对齐简表】并等待用户确认；收到确认后再执行【阶段二：代码生成与 MP4 渲染导出】（除非用户在 `brief.md` 中声明“无需确认、直接出片”）。
- **视觉风格判定优先级**：
  1. 若存在 `assets/ref_style.mp4`（或用户指定的风格参考视频），优先提取其节奏、配色、版式与转场氛围作为动效设计基准，**严禁将 `ref_style.*` 直接作为正片画面剪入成片**；
  2. 若无参考视频但 `brief.md` 指定了风格偏好，按用户偏好执行；
  3. 若两者均未提供，自动根据主题与素材形态匹配风格（开源/AI/软件类 → 暗色极简科技卡片风；数据/科普类 → 清晰网格信息图风；产品/品牌类 → 杂志视差层次风；强反差盘点类 → 高对比快节奏卡点风）。
- **素材严格映射与自动兜底**：只调用 `assets/` 中真实存在且非 `ref_` 前缀的正片素材文件；任何可选素材缺失时按第 2 节规则自动兜底，不报错中断。

## 2. 目录结构与缺省自动兜底规则
自动创建缺失的 `build/` 与 `output/` 目录；对未提供的文件按以下优先级兜底：
- **`brief.md` 缺失**：直接提取当前对话中的主题、卖点与规格。
- **`ref_style.mp4` 缺失**：跳过样例风格提取，按 `brief.md` 风格偏好或系统自动风格匹配规则执行。
- **`assets/` 为空或某幕缺少正片图片/视频**：自动切换为纯代码视觉生成（卡片组件、动态图表、光影背景、精细 SVG/Canvas/Three.js 元素），不留空白框。
- **`logo.png` 缺失**：跳过角标渲染。
- **`voiceover.mp3` 缺失**：有可用 TTS 且需旁白时自动生成 `build/voiceover.mp3` 并按实际时长回填时间轴；无旁白需求时按目标总时长生成纯动效 + 字幕视频。
- **有 `voiceover.mp3` 但无 `script.txt`**：按音频实际时长切分镜，转写生成台词与字幕初稿供用户核对专有名词。
- **有 `voiceover.mp3` 且有 `script.txt`**：严格采用 `script.txt` 原文做字幕与分镜，严禁改写台词。
- **`bgm.mp3` 或 `sfx/` 缺失**：跳过缺失的音频文件，其余音轨正常混音封装。

## 3. 防 PPT 渲染铁律（阶段二强制执行）
1. **渲染技术栈锁定**：严禁使用 Python Pillow / OpenCV 基础几何图元（`rectangle`、`ellipse`、`arc`、`polygon`、`line`）手搓视频画面；必须生成 **HTML5 + 精细内联 SVG + CSS3/Canvas/GSAP** 动效网页，通过无头浏览器按 `1/fps` 逐帧截取高分辨率 PNG 序列。
2. **矢量图标与视觉精度要求**：所有图标（摄像机、人形、锁、仪表盘、箭头等）必须使用**精细多路径 SVG**（带圆角端点 `stroke-linecap="round"`、圆角拐角 `stroke-linejoin="round"`、渐变描边与多层结构细节），禁止用 2–3 个基础几何图形粗暴拼接。
3. **禁止“静态 PPT 双栏”与单镜头死撑**：任何单镜头静态停留不得超过 **3.5 秒**；超过 4 秒的段落必须拆分为多个递进子镜头，或驱动全局虚拟摄像机（缩放 `scale`、平移 `translate`、微倾角）做连续推拉摇移；元素必须放入有层次的**容器卡片、连接导轨或空间网格**中，禁止在纯黑背景下孤立摆放图标和文字。
4. **三段式动效生命周期（入场 + 持续动态 + 退场）**：
   - **入场（0.3–0.5s）**：使用弹簧曲线或 `cubic-bezier(0.34, 1.56, 0.64, 1)` 带轻微过冲回弹，禁止瞬间跳出；
   - **停留期**：必须存在持续微动态（呼吸缩放、数字真实滚动 Odometer、流光扫描、微幅悬浮），画面任何时刻不能完全静止；
   - **退场（0.2–0.3s）**：必须有明确退场动画（缩小淡出、侧向滑出或被下一镜头遮罩推走），禁止硬切消失。
5. **三层视觉景深架构**：
   - **底层**：径向暗色渐变 + 缓慢流动的网格/光斑氛围；
   - **中层**：半透明磨砂/微发光边框卡片 + 精细 SVG 图形与连接动效；
   - **顶层**：高对比主标题、高亮数字与安全区字幕（强制避开底部 20% 平台 UI 遮挡区）。

## 4. 执行步骤

### 阶段一：输入解析与分镜时间轴（`build/storyboard.json`）
1. 解析 `brief.md`（主题、卖点、画幅分辨率、帧率、风格偏好），扫描 `assets/` 与 `sfx/` 真实可用文件，明确区分 `ref_style.*`（仅参考）与 `01_xxx`（正片素材）。若上游 `github-video-prep` 已写出分镜初稿，在此校准时间轴、素材映射与音效点，不要另起一份互不相干的分镜。
2. 确定总时长与每幕起止秒数（`scene[i].endSec === scene[i+1].startSec`），写入 `build/storyboard.json`（包含 `meta` 与每幕的 `id`、`startSec`、`endSec`、`assets`、`fallbackVisual`、`visualPrompt`、`motionCue`、`narration`、`subtitles`、`sfxCues`）。`meta` 至少包含正数 `width`、`height`、`fps`，以及总时长 `totalDurationSec`（也接受旧字段 `durationSec`）。有旁白时把相对路径写入 `meta.audioSource`（也接受旧字段 `meta.voiceover`）；有 BGM 时写入 `meta.bgm`。音效点优先写 `sfxCues[].type`，也接受旧字段 `sfxCues[].id`。
3. 向用户展示分镜对齐简表，等待确认。

### 阶段二：动效生成与 MP4 渲染导出
1. **生成确定性动效页面（`build/scene.html`）**：严格按防 PPT 渲染铁律与 `storyboard.json` 锁定画布宽高与高 DPI，实现 `window.renderAt(timeSec)` 确定性渲染函数（所有位移动画、缓动、视频 seek 及字幕高亮完全由 `timeSec` 驱动，禁止依赖不可控的 `requestAnimationFrame` 自由累加）。
2. **导出字幕（`build/subtitles.srt`）**：按时间轴生成标准 SRT 字幕。字幕必须画进 `scene.html`（烧录在画面上）；SRT 是给用户校对用的旁路文件，合成脚本不会再把 SRT 封进 MP4。
3. **逐帧渲染与封装（`output/final_video.mp4`）**：
   - 运行 `scripts/render_frames.js` 按 `1 / fps` 步长逐帧截取高清 PNG 序列至 `build/frames/`；
   - 运行 `scripts/compose_mp4.py` 混入旁白、存在的 `sfx/` 音效及自动压低音量的 `bgm.mp3`（sidechain ducking），编码输出 `output/final_video.mp4`（`libx264`、`yuv420p`、`crf 18`、音频存在时 `aac 192k`）。
4. 检查成片路径、时长与音画同步状态并向用户汇报。

## 5. 脚本接口（全项目通用）

阶段二只调用本仓库的共享脚本完成截帧和封装。不要另写截帧器或编码器，也不要在脚本里写死某一支片子的根目录、帧率或时长。

```bash
npm install
npx playwright install chromium
node scripts/render_frames.js
python3 scripts/compose_mp4.py
```

- 分辨率、帧率、时长只信 `build/storyboard.json` 的 `meta.width`、`meta.height`、`meta.fps`，以及 `meta.totalDurationSec`（旧分镜里的 `meta.durationSec` 同样有效）。第 `i` 帧的时间是 `i / fps`（从 0 起）。
- `build/scene.html` 必须定义 `window.renderAt(timeSec)`。它可以返回 Promise（例如需要 seek `<video>`）。同一 `timeSec` 必须得到同一帧。
- 页面引用的图片、字体、JSON 和 GSAP 用相对路径放在项目内。截帧脚本用 Playwright 打开页面，并在 `127.0.0.1` 上提供静态服务，这样 `fetch()` 和 ES module 也能加载相对资源。截帧时不要依赖外网 CDN。
- 渲染机需要能显示中文的字体（Noto Sans CJK、思源黑体、文泉驿微米黑、苹方或微软雅黑均可）。
- 旁白查找顺序：`meta.audioSource`、旧字段 `meta.voiceover`、`assets/voiceover.*`、`build/voiceover.*`。BGM 查找顺序：`meta.bgm`、`assets/bgm.*`。扩展名接受 mp3 / wav / m4a / aac / ogg / flac。
- 音效目录优先项目根目录 `sfx/`，其次 `assets/sfx/`。文件名与 `sfxCues[].type` 或旧字段 `sfxCues[].id` 相同。没有同名文件时，按 `sfx/README.md` 的别名表查找 `whoosh` / `pop` / `tick`。仍然没有就跳过该条，不中断。
- 有旁白且有 BGM 时，对 BGM 做 sidechain ducking。没有任何音轨时只出画面，不编 AAC。
- 成片路径固定为 `output/final_video.mp4`。
