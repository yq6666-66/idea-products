# idea-products · 点子产品库

按用途浏览独立项目。点项目名看中文说明，或直接查 [启动命令、示例和演示视频](products/README.md)。

**快速体验**　[材料压缩演示](products/docfit-guard/docs/qa/demo.mp4) · [Word 模板检查示例](products/docxtpl-lint/docs/demo-zh.svg) · [端口排查演示](products/port-check/videos/demo.mp4)

## 仓库维护

| 项目 | 用途 |
| --- | --- |
| [gitignore-audit](products/gitignore-audit/README.md) | 找出已提交却被忽略的文件，以及可能漏掉的构建产物 |
| [hardcoded-path-scan](products/hardcoded-path-scan/README.md) | 定位代码和配置中写死的本机路径 |
| [md-dead-links](products/md-dead-links/README.md) | 检查 Markdown 中的本地链接和外部网址 |
| [stale-todos](products/stale-todos/README.md) | 按引入时间整理 TODO 和 FIXME |
| [submodule-audit](products/submodule-audit/README.md) | 批量检查子模块缺失、提交偏移和远端地址 |
| [worktree-cleanup-preview](products/worktree-cleanup-preview/README.md) | 预览可清理的工作树和已合并分支，不执行删除 |

## 开发与排障

| 项目 | 用途 |
| --- | --- |
| [startup-cmds](products/startup-cmds/README.md) | 从项目配置中找出可用的启动命令 |
| [dep-scan](products/dep-scan/README.md) | 核对依赖版本和已知漏洞，生成升级清单 |
| [port-check](products/port-check/README.md) | 查看谁在占用端口以及进程如何启动 |
| [log-slimmer](products/log-slimmer/README.md) | 按大小检查日志，预览归档范围并保留原文件 |
| [dev-helpers](products/dev-helpers/README.md) | 原型合集，保留日志、依赖和端口检查的早期实现。日常使用建议选上方独立工具 |
| [codex-reconnecting-troubleshooting](products/codex-reconnecting-troubleshooting/README.md) | 排查 Windows 上 Codex Desktop 反复重连的问题 |

## AI 助手与协作

| 项目 | 用途 |
| --- | --- |
| [handoff-pack](products/handoff-pack/README.md) | 整理编程助手会话，检查交接包是否缺轮次或包含敏感信息 |
| [skill-deps-gate](products/skill-deps-gate/README.md) | 根据离线快照检查技能声明的工具和服务器依赖（MVP） |
| [mcp-tool-drift](products/mcp-tool-drift/README.md) | 比较不同客户端的 MCP 工具快照，识别工具增删和参数变化 |
| [agent-value](products/agent-value/README.zh-CN.md) | 按个人任务的成本、耗时和质量比较模型与调用方式 |
| [codex-clone-launcher](products/codex-clone-launcher/README.zh-CN.md) | 为多个 Codex Desktop 实例创建独立的数据目录 |
| [qq-persona-audit](products/qq-persona-audit/README.md) | 检查 QQ 机器人的人设配置和模拟对话表现 |

## 文档与演示

| 项目 | 用途 |
| --- | --- |
| [docfit-guard](products/docfit-guard/README.md) | 压缩 JPG 和 PNG 材料，用 OCR 和人工复核检查关键文字（候选版） |
| [docxtpl-lint](products/docxtpl-lint/README.zh.md) | 检查 Word 模板中的标签和数据，定位到段落或单元格 |
| [demo-proof](products/demo-proof/README.md) | 记录演示证据，生成可离线查看的中英文验收报告 |

## 学习与公益

| 项目 | 用途 |
| --- | --- |
| [glass-forest](products/glass-forest/README.md) | 《玻璃里的假森林》帮助志愿者复查窗户反光和防鸟撞贴纸（开发中） |
| [lecture-md-index](products/lecture-md-index/README.md) | 根据课程字幕生成带时间戳的学习大纲（仅有方案） |

## 获取与使用

以端口查询为例，在终端中执行以下命令。

```sh
git clone https://github.com/yq6666-66/idea-products.git
cd idea-products/products/port-check
python port-check.py --help
```

[历史发行版](https://github.com/yq6666-66/idea-products/releases) 按产品名区分，例如 `docxtpl-lint/v2.0.1`。迁入前的标签保留原仓库目录结构，归档分支已合入主线。

## 维护与许可

每个项目单独放在 `products/` 下。新增前先核对是否已有成熟开源工具覆盖需求。小工具优先采用单脚本，默认只读，涉及写入或清理时先说明影响。新增项目时同步更新本页和使用索引，运行 `python scripts/check_catalog.py` 检查目录与链接。

仓库采用 [MIT 许可](LICENSE)。各产品及第三方资源的授权范围见对应目录中的许可证和声明。
