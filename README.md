# idea-products

点子产品库。把日常冒出来的点子做成可开源的小工具，一个点子对应 `products/` 下的一个子目录，每个产品各自独立。

## 约定

每个产品尽量保持单脚本或极小 CLI，默认只读，不自动删改仓库内容。上传新产品前，先核对是否已有成熟开源项目完全覆盖；有就直接用，不必重复造轮子。

## 目录

见 [`products/`](./products/)，每个子目录是一个独立产品：

1. [`log-slimmer`](./products/log-slimmer/)：日志按大小列出，超期清单先 dry-run，备份后才归档，原文件不删。演示：[demo.py](./products/log-slimmer/demo.py)，视频：[演示](./products/log-slimmer/videos/demo.mp4)、[技术](./products/log-slimmer/videos/technical.mp4)。
2. [`dep-scan`](./products/dep-scan/)：扫一个项目的依赖，对照已装与最新版，漏洞按严重程度排序，只出升级清单，不自动升级。演示：[demo.py](./products/dep-scan/demo.py)，视频：[演示](./products/dep-scan/videos/demo.mp4)、[技术](./products/dep-scan/videos/technical.mp4)。
3. [`port-check`](./products/port-check/)：输入端口报出属主进程和启动命令，`--common` 查常用开发端口，不杀进程。演示：[demo.py](./products/port-check/demo.py)，视频：[演示](./products/port-check/videos/demo.mp4)、[技术](./products/port-check/videos/technical.mp4)。
4. [`md-dead-links`](./products/md-dead-links/)：扫仓库 Markdown 的本地与外链，报告断链和超时，不改文件。
   演示：<https://github.com/yq6666-66/idea-products/tree/main/products/md-dead-links/demo>（在产品目录执行 `python3 check.py demo`）
5. [`worktree-cleanup-preview`](./products/worktree-cleanup-preview/)：只读预览可能没用的 worktree 和已合进主线的本地分支，不删除任何东西。
   演示：<https://github.com/yq6666-66/idea-products/blob/main/products/worktree-cleanup-preview/demo/run.py>（在产品目录执行 `python3 demo/run.py`）
6. [`stale-todos`](./products/stale-todos/)：扫代码注释里的 TODO 与 FIXME，用 git blame 按年龄排序，只读。
   演示：<https://github.com/yq6666-66/idea-products/blob/main/products/stale-todos/demo/run.py>（在产品目录执行 `python3 demo/run.py`）

7. [`startup-cmds`](./products/startup-cmds/)：进一个项目目录，一次列出 `package.json`、Makefile、justfile、`pyproject.toml` 里的启动命令，只列不执行。演示：[demo.py](./products/startup-cmds/demo.py)。

8. [`gitignore-audit`](./products/gitignore-audit/)：双向查 `.gitignore`，一边是已入库却命中规则的文件，一边是没入库、但长得像构建产物或本地文件的文件，只列不执行。演示：[demo.py](./products/gitignore-audit/demo.py)。

9. [`hardcoded-path-scan`](./products/hardcoded-path-scan/)：扫代码与配置文件里写死的绝对路径（Windows 盘符、UNC、`/home/`、`/Users/` 这一类），按文件分组列出，只读报告，不改文件。演示：[demo.py](./products/hardcoded-path-scan/demo.py)。

10. [`submodule-audit`](./products/submodule-audit/)：扫一个根目录下所有本地 git 仓库，逐个回答子模块健不健康（未初始化、提交不一致、合并冲突、URL 漂移、嵌套漏初始化、远端不存在的提交、远端不可达），只读报告，不 init、不 update。演示：[demo.py](./products/submodule-audit/demo.py)。
11. [`qq-persona-audit`](./products/qq-persona-audit/)：给 LangBot / NapCat 机器人的整套人设配置做只读体检，查 AI 腔、碎话短句、quote 回复、美咲句长、唱歌点歌接线、模型参数，再拿 5 条模拟群聊消息跑一遍，按严重程度排序出哪条最露馅。演示：[demo.py](./products/qq-persona-audit/demo.py)。

## 从独立仓库迁入的项目

12. [`handoff-pack`](./products/handoff-pack/) 把已导出的编程助手会话整理成交接包，检查内容缺失和敏感信息。
13. [`lecture-md-index`](./products/lecture-md-index/) 从视频字幕生成带时间戳的 Markdown 学习大纲。目前只有设计说明。
14. [`glass-forest`](./products/glass-forest/) 《玻璃里的假森林》帮助志愿者检查窗户反光和防鸟撞贴纸的覆盖情况。
15. [`agent-value`](./products/agent-value/) 按个人任务的成本、耗时和质量比较模型与使用方式。
16. [`codex-clone-launcher`](./products/codex-clone-launcher/) 为多个 Codex Desktop 实例创建独立的配置和数据目录。
17. [`codex-reconnecting-troubleshooting`](./products/codex-reconnecting-troubleshooting/) 排查 Windows 上 Codex Desktop 在代理或 VPN 环境下反复重连的问题。

18. [`docfit-guard`](./products/docfit-guard/)：压小不压糊，离线 JPG/PNG 材料压缩验收与关键区域 OCR、人审双闸门，支持中英文、十份材料批量、匿名报告。演示：[185秒实际操作](./products/docfit-guard/docs/qa/demo.mp4)；[R3 验收矩阵](./products/docfit-guard/docs/qa/round2/MATRIX.md)。

19. [`demo-proof`](./products/demo-proof/) 演示验收卡，记录演示证据并生成可离线查看的中英文验收报告。
20. [`docxtpl-lint`](./products/docxtpl-lint/) 检查 Word 模板中的标签和数据匹配问题，定位到段落或表格单元格。旧版 Pages 试用链接和 Action 地址已停用。

使用时请先进入对应的产品目录。原文档中的旧仓库地址已停用，历史版本见 [Releases](https://github.com/yq6666-66/idea-products/releases)，标签以产品名开头。各项目保留自己的许可证和构建说明。

## 许可

MIT。详见 [LICENSE](./LICENSE)。
