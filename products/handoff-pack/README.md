# handoff-pack v2.0.0

本地跨编程助手会话交接包生成、诊断与安全检查工具。不调用任何模型，零第三方运行时依赖（仅使用 Python 标准库），按确定性规则把已导出的会话记录整理为受 UTF-8 字节上限约束的交接包，并在交接前核查超限、漏掉第 1 轮、轮次断层、明文凭据泄露及隐藏提示词注入。

## 核心能力

1. 多助手多格式解析：支持标准 JSON/JSONL、Codex CLI（含 `<environment_context>` 过滤与 `event_msg` 回退）、Claude Code（过滤 `isMeta`/`isSidechain`/`progress`）、Cursor `agent-dump`、Gemini CLI（`contents`/`parts`）、Cline `ui_messages.json`、OpenCode 与 Aider `.aider.chat.history.md`。
2. 确定性裁剪与索引：始终保留第 1 轮用户需求；从截止轮次往前倒序装填最近轮次（用户输入截断留开头，助手回复截断留结尾，支持 CommonMark 围栏追踪与软边界对齐）；省略轮次每轮仅留一行索引，标注原始行号（`L{line}`）、涉及文件与错误信号（`err:`），并自动汇总 `## Referenced Files`。
3. 顶部三件套与静态规则提示：支持 `--next-goal`、`--constraint` 与 `--rejected` 在顶部独立置顶声明下一步目标、硬约束禁区与已排除方案；自动只读探测工作区 `AGENTS.md` / `CLAUDE.md` / `.cursorrules` 并在元数据提示 `repo_rules`，不复制全文挤占预算。
4. 多模板与项目配置：支持 `markdown`、`cursor-mdc`（带 YAML frontmatter）与 `xml-envelope`（用 `<historical_conversation>` 隔离历史正文）三种输出风格；支持通过 `.handoff-pack.toml` 保存默认参数，命令行参数始终优先覆盖。
5. 全链路安全防护：内置 30 条静态密钥/凭据规则（覆盖主流云与模型 Key、终端内联密码、Cookie、OTP 种子、`.npmrc`、`.netrc`、`kubeconfig`），拦截 Unicode Tag 走私、BiDi 覆盖、零宽字符、ChatML/`[INST]` 控制符伪造、HTML 注释与远程 Markdown 图片外传；支持显式 `--redact-secrets`、`--strip-invisible` 与 `--sanitize-delimiters`。
6. 三位一体 CLI：提供 `inspect`（只读逐轮诊断与 Token 估算）、`pack`（确定性打包与 `--dry-run`）与 `check`（交接包与 `--raw-session` 原始会话审计）。

## 安装与运行

要求 Python 3.11 及以上版本，零第三方运行时依赖。

可编辑安装后直接使用 `handoff-pack` 命令：

```powershell
python -m pip install -e .
handoff-pack --version
```

也可以不安装，直接通过模块运行：

```powershell
$env:PYTHONPATH = "src"
python -m handoff_pack --help
```

## 常用命令

1. 打包前只读诊断会话结构、Token 估算与安全风险：

```powershell
handoff-pack inspect .\tests\fixtures\codex_export.jsonl
handoff-pack inspect .\tests\fixtures\codex_export.jsonl --json
```

2. 生成交接包并立即严格检查：

```powershell
handoff-pack pack --input .\tests\fixtures\short_session.json --from codex --to claude-code --cwd D:\repo\demo --output .\handoff.md --check
```

3. 使用完整安全防护与 XML 隔离信封模板：

```powershell
handoff-pack pack --input .\session.jsonl --from codex --to claude-code --cwd D:\repo\demo --next-goal "完成 token.py 错误码细分并补齐单测" --constraint "不要修改外部 API 返回字段" --rejected "不要用内存 dict 缓存" --include-tool-names --include-git --redact-secrets --strip-invisible --sanitize-delimiters --output-style xml-envelope --output .\handoff.md --check --strict
```

4. 使用项目根目录 `.handoff-pack.toml` 默认配置（无需每次重复输入参数）：

```toml
from = "codex"
to = "claude-code"
max_bytes = 16000
output_style = "xml-envelope"
strip_invisible = true
sanitize_delimiters = true
constraints = ["不要修改外部 API 返回字段"]
```

```powershell
handoff-pack pack --input .\session.jsonl --output .\handoff.md --check
```

5. 独立检查交接包或直接审计原始会话文件：

```powershell
handoff-pack check .\handoff.md --max-bytes 16000 --strict
handoff-pack check --raw-session .\session.jsonl
handoff-pack check --list-rules
```

## 退出码

| 退出码 | 含义 |
| --- | --- |
| `0` | 执行成功，且所有启用的检查项通过 |
| `1` | 参数/配置错误、文件读写失败、尝试覆写源文件或输入格式无法解析 |
| `2` | 检查未通过（超字节上限、缺失第 1 轮、缺失历史声明、检出疑似密钥、隐藏 Unicode/控制符伪造，或 `--strict` 下触发告警） |

## 运行测试

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -v
```
