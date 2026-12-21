# 音效

`sfx/` 是可选的公共音效目录。合成脚本按分镜里的 `sfxCues[].type` 找文件，也接受旧字段 `sfxCues[].id`：先找同名文件，找不到再查下面的别名。某个音效不存在就跳过，片子继续封装。

也接受扩展名 `.wav`、`.mp3`、`.m4a`、`.aac`、`.ogg`、`.flac`。另外会再看一眼 `assets/sfx/`，项目根目录的 `sfx/` 优先。

## 三份占位音色

仓库里带的 `whoosh.wav`、`pop.wav`、`tick.wav` 是脚本 `scripts/make_placeholder_sfx.py` 用公式合成的短促提示音，不是从音效库采来的，也不是成品声音设计。只为了在没有素材时能听见触发点。

| 文件 | 时长 | 怎么来的 |
| --- | --- | --- |
| `whoosh.wav` | 0.40 秒 | 噪声经下滑低通，叠一条从约 880 Hz 降到 160 Hz 的正弦 |
| `pop.wav` | 0.12 秒 | 520 Hz 指数衰减正弦，开头 12 毫秒带一点噪声 |
| `tick.wav` | 0.045 秒 | 1760 Hz 极短衰减正弦 |

重新生成（结果是确定的）：

```bash
python3 scripts/make_placeholder_sfx.py
```

正式片子请换成你有权发布的录音，文件名可以沿用这三份，或做成与 `sfxCues[].id` 同名的文件。不要把来路不明的音效提交进公开仓库。

## 别名

同名文件始终优先。只有找不到 `sfx/<id>.*` 时，才使用下表：

| 分镜里的 id | 改用 |
| --- | --- |
| `whoosh`、`whoosh_in`、`share_whoosh`、`swipe` | `whoosh` |
| `pop`、`like_pop`、`click_soft`、`coin_soft` | `pop` |
| `tick`、`ui_tick`、`keyboard_tap` | `tick` |

其他 id 没有别名。需要那种声音时，放一份同名文件即可，例如 `sfx/lock_click.wav`。
