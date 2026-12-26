# products

每个子目录是一个独立小产品，互不混用。建议结构：

```
products/<name>/
  README.md   # 一句话用途、怎么跑、自包含演示或夹具
  <script>    # 主入口
```

当前产品：

1. `log-slimmer/`：日志按大小列出，超期清单先 dry-run，备份后才归档。演示：[demo.py](./log-slimmer/demo.py)，视频：[演示](./log-slimmer/videos/demo.mp4)、[技术](./log-slimmer/videos/technical.mp4)。
2. `dep-scan/`：依赖已装与最新版对照，漏洞按严重程度排序，只出升级清单。演示：[demo.py](./dep-scan/demo.py)，视频：[演示](./dep-scan/videos/demo.mp4)、[技术](./dep-scan/videos/technical.mp4)。
3. `port-check/`：端口属主进程与启动命令速查，不杀进程。演示：[demo.py](./port-check/demo.py)，视频：[演示](./port-check/videos/demo.mp4)、[技术](./port-check/videos/technical.mp4)。
4. `md-dead-links/`：Markdown 断链与超时报告。
5. `worktree-cleanup-preview/`：worktree 与已合并分支的只读预览。
6. `stale-todos/`：TODO 与 FIXME 按引入年龄排序的只读扫描。
7. `startup-cmds/`：四个文件的启动命令只读汇总，只列不执行。演示：[demo.py](./startup-cmds/demo.py)。
8. `gitignore-audit/`：已入库命中规则与未入库疑似产物的双向只读审计，只列不执行。演示：[demo.py](./gitignore-audit/demo.py)。
9. `hardcoded-path-scan/`：写死绝对路径的只读扫描，按文件分组列出。演示：[demo.py](./hardcoded-path-scan/demo.py)。
10. `submodule-audit/`：跨仓库子模块健康只读审计，按严重程度排序。演示：[demo.py](./submodule-audit/demo.py)。
11. `qq-persona-audit/`：QQ 拟人人设只读体检，含 SKILL.md、检查清单与审计脚本。演示：[demo.py](./qq-persona-audit/demo.py)。

## 从独立仓库迁入的项目

12. [`handoff-pack`](./handoff-pack/) 把已导出的编程助手会话整理成交接包，检查内容缺失和敏感信息。
13. [`lecture-md-index`](./lecture-md-index/) 从视频字幕生成带时间戳的 Markdown 学习大纲。目前只有设计说明。
14. [`glass-forest`](./glass-forest/) 《玻璃里的假森林》帮助志愿者检查窗户反光和防鸟撞贴纸的覆盖情况。
15. [`agent-value`](./agent-value/) 按个人任务的成本、耗时和质量比较模型与使用方式。
16. [`codex-clone-launcher`](./codex-clone-launcher/) 为多个 Codex Desktop 实例创建独立的配置和数据目录。
17. [`codex-reconnecting-troubleshooting`](./codex-reconnecting-troubleshooting/) 排查 Windows 上 Codex Desktop 在代理或 VPN 环境下反复重连的问题。

19. [`demo-proof`](./demo-proof/) 演示验收卡，记录演示证据并生成可离线查看的中英文验收报告。
20. [`docxtpl-lint`](./docxtpl-lint/) 检查 Word 模板中的标签和数据匹配问题，定位到段落或表格单元格。旧版 Pages 试用链接和 Action 地址已停用。

使用时请先进入对应的产品目录。原文档中的旧仓库地址已停用，历史版本见 [Releases](https://github.com/yq6666-66/idea-products/releases)，标签以产品名开头。各项目保留自己的许可证和构建说明。
