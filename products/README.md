# 产品使用索引

[返回首页](../README.md) · [历史发行版](https://github.com/yq6666-66/idea-products/releases)

在对应产品目录执行命令。点击项目名查看环境要求和完整步骤。Python 工具建议分别使用虚拟环境，脚本示例中的 `python` 指 Python 3。

## 仓库维护

| 项目 | 入口 | 示例与资料 |
| --- | --- | --- |
| [gitignore-audit](gitignore-audit/README.md) | Python · [gitignore-audit.py](gitignore-audit/gitignore-audit.py) | [演示](gitignore-audit/demo.py) |
| [hardcoded-path-scan](hardcoded-path-scan/README.md) | Python · [hardcoded-path-scan.py](hardcoded-path-scan/hardcoded-path-scan.py) | [演示](hardcoded-path-scan/demo.py) |
| [md-dead-links](md-dead-links/README.md) | Python · [check.py](md-dead-links/check.py) | [演示](md-dead-links/demo/) |
| [stale-todos](stale-todos/README.md) | Python · [scan.py](stale-todos/scan.py) | [演示](stale-todos/demo/run.py) |
| [submodule-audit](submodule-audit/README.md) | Python · [submodule-audit.py](submodule-audit/submodule-audit.py) | [演示](submodule-audit/demo.py) |
| [worktree-cleanup-preview](worktree-cleanup-preview/README.md) | Python · [preview.py](worktree-cleanup-preview/preview.py) | [演示](worktree-cleanup-preview/demo/run.py) |

## 开发与排障

| 项目 | 入口 | 示例与资料 |
| --- | --- | --- |
| [startup-cmds](startup-cmds/README.md) | Python · [startup-cmds.py](startup-cmds/startup-cmds.py) | [演示](startup-cmds/demo.py) |
| [dep-scan](dep-scan/README.md) | Python · [dep-scan.py](dep-scan/dep-scan.py) | [演示](dep-scan/demo.py) · [视频](dep-scan/videos/demo.mp4) · [技术说明](dep-scan/videos/technical.mp4) |
| [port-check](port-check/README.md) | Python · [port-check.py](port-check/port-check.py) | [演示](port-check/demo.py) · [视频](port-check/videos/demo.mp4) · [技术说明](port-check/videos/technical.mp4) |
| [log-slimmer](log-slimmer/README.md) | Python · [log-slimmer.py](log-slimmer/log-slimmer.py) | [演示](log-slimmer/demo.py) · [视频](log-slimmer/videos/demo.mp4) · [技术说明](log-slimmer/videos/technical.mp4) |
| [dev-helpers](dev-helpers/README.md) | Python · [日志](dev-helpers/log-slimmer.py) · [依赖](dev-helpers/dep-scan.py) · [端口](dev-helpers/port-check.py) | 早期原型 |
| [codex-reconnecting-troubleshooting](codex-reconnecting-troubleshooting/README.md) | Windows · 先读指南，再查看[诊断脚本](codex-reconnecting-troubleshooting/scripts/diagnose-codex-network.ps1) | [排障资料](codex-reconnecting-troubleshooting/docs/) |

## AI 助手与协作

| 项目 | 入口 | 示例与资料 |
| --- | --- | --- |
| [handoff-pack](handoff-pack/README.md) | Python · `python -m pip install -e .` 后运行 `python -m handoff_pack --help` | [文档](handoff-pack/docs/) |
| [skill-deps-gate](skill-deps-gate/README.md) | Python 3.12 · 安装 requirements.txt 后运行 `python -m skill_deps_gate --help` | [样例](skill-deps-gate/fixtures/) |
| [mcp-tool-drift](mcp-tool-drift/README.md) | Python · [cli.py](mcp-tool-drift/cli.py) | [演示](mcp-tool-drift/demo/run.py) |
| [agent-value](agent-value/README.zh-CN.md) | Tauri 2 · 先构建 [Web 前端](agent-value/web/)，再构建 [桌面端](agent-value/src-tauri/) | [文档](agent-value/docs/) |
| [codex-clone-launcher](codex-clone-launcher/README.zh-CN.md) | Tauri · `npm ci` 后运行 `npm run tauri:dev` | [下载 v0.24.13](https://github.com/yq6666-66/idea-products/releases/tag/codex-clone-launcher%2Fv0.24.13) |
| [qq-persona-audit](qq-persona-audit/README.md) | Python · [audit.py](qq-persona-audit/audit.py) | [演示](qq-persona-audit/demo.py) |

## 文档与演示

| 项目 | 入口 | 示例与资料 |
| --- | --- | --- |
| [docfit-guard](docfit-guard/README.md) | Node.js 24 · `node scripts/serve.mjs` | [演示视频](docfit-guard/docs/qa/demo.mp4) · [验收矩阵](docfit-guard/docs/qa/round2/MATRIX.md) |
| [docxtpl-lint](docxtpl-lint/README.zh.md) | Python · `python -m pip install .` 后运行 `docxtpl-lint --help` | [输出示例](docxtpl-lint/docs/demo-zh.svg) · [模板](docxtpl-lint/examples/) |
| [demo-proof](demo-proof/README.md) | Python 3.11+ · `python -m demo_proof edit --workspace ./workspace/my-project` | [示例](demo-proof/examples/) · [验证记录](demo-proof/docs/verification.md) |

## 学习与公益

| 项目 | 入口 | 示例与资料 |
| --- | --- | --- |
| [glass-forest](glass-forest/README.md) | Node.js 20+ · `npm run dev` | — |
| [lecture-md-index](lecture-md-index/README.md) | 规划中，暂无可执行程序 | — |

## 迁入项目

旧仓库的文档和开发记录可能仍提到原地址。当前源码以本仓库 `main` 下的产品目录为准。子目录内的 `.github/workflows/` 仅保留原配置，不会自动在本仓库运行。
