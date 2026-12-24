# lecture-md-index

本地命令行小工具：给已经下载到本机的课程视频和一份现成字幕（`.srt` / `.vtt`），生成带时间戳的 Markdown 学习大纲，可用 MarkText 打开，方便对照播放器跳到某一段。

## 当前状态

仓库已建立，目前只有本 README、MIT 许可证和 Python 忽略规则。第一版命令还没有写。

## 第一版范围

- 全程离线、只读视频和字幕，只写出 Markdown。不改视频，不上传。
- 用 Python 3.10+ 标准库解析字幕，不引入 pysrt 一类依赖。
- 不上语音识别（不做 Whisper），不对接 AutoClip，不做 MCP，不处理课件 PDF。
- 字幕是必选输入。没有字幕就明确报错退出，不会悄悄去联网识别。
- 本机 ffmpeg/ffprobe 只负责探测时长和可选的静音切段。没装 ffmpeg 时，只要给了字幕，仍然能生成大纲。

## 计划中的用法

```bash
python lecture-md-index.py fixtures/lecture.mp4 --subtitles fixtures/lecture.srt -o fixtures/lecture.md
```

需要静音切段时再加 `--silence`。

生成的 Markdown 文首写视频和字幕的相对路径；每段一个二级标题，带序号和 `HH:MM:SS` 起止时间，下面是该段字幕原文，并附一条 `视频相对路径#t=秒数` 的链接。MarkText 通常不会一点就跳进视频，复习时仍对照播放器手动跳，或用浏览器打开这条链接。第一版不单独做播放器页面。

验收只用仓库里的无版权夹具，不提交有版权的网课。

## 建议步骤

1. 只做「字幕 → Markdown」，含夹具和测试，不强制安装 ffmpeg。
2. 接上 ffprobe/ffmpeg，做时长校验和可选的静音切段。
3. 补 Windows 下的编码、路径，并收束 README。

## 许可

MIT
