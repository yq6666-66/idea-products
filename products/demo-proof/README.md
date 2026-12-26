# 演示验收卡 · Demo Proof

[English](README.en.md) · [开发方案 V1.0](docs/plan/README.md) · [验证记录](docs/verification.md)

录入演示证据，导出评审能离线打开的中英文仪表盘。用版本和文件指纹区分「作者说通过」「当前证据与登记记录一致」「未验证」。不需要将材料发到网络。

## 作者端

需要 Python 3.11+ 和桌面浏览器，无需安装 Python 包。克隆或解压源代码，进入 `products/demo-proof` 后运行以下命令。

```sh
python -m demo_proof edit --workspace ./workspace/my-project
```

打开终端显示的本机地址。填写稳定的项目编号、完整目标 Git 提交号、环境和验收项；选中本地截图、视频或纯文本日志并挂到相应验收项。保存草稿后，用同一工作区重开即可继续。确定证据后明确点击「登记当前证据」，再预览和导出。选择 English 不会更改填写内容。移除证据条目不会自动删除原文件；工作区中已复制的文件和导出包仍由作者管理。

异常条目也能带说明导出，关联的作者「通过」会降为「未验证」，异常媒体不打包。相比通过数量，优先看仪表盘的复查提示。使用 Ctrl+C 停止本地编辑器。

## 评审端

解压可信来源的 ZIP，保留目录结构，打开 `index.html`。切换 English、查看证据和跳转状态均可断网完成，不需要 Python。若需复核文件字节，可运行：

```sh
python -m demo_proof verify ./extracted-card
```

复核校验清单可查文件改变或缺失，不能认证录制来源、防止恶意方重写整包或证明执行过游戏测试。不要打开来源不明的报告或泄露项目日志。

## 自带示例与命令行

原创建材是合成演示，不是 Unity 或真实网站的运行记录。输入示例与媒体在 `examples/`。

```sh
python -m demo_proof seal examples/game.json --out examples/game-sealed.local.json
python -m demo_proof build examples/game-sealed.local.json --out out/game
python -m demo_proof verify out/game
```

导出目录与对应 `.zip` 同时生成，路径已存在会拒绝覆盖。若登记 JSON 放在别处，可在 build 时加 `--evidence-root examples`。在游戏样例把录像声明改成旧提交，保留原指纹再次生成，即可看得分项降为未验证。

```sh
python -m demo_proof seal examples/web-before.json --out examples/web-before-sealed.local.json
python -m demo_proof seal examples/web-after.json --out examples/web-after-sealed.local.json
python -m demo_proof build examples/web-before-sealed.local.json --out out/web-before
python -m demo_proof build examples/web-after-sealed.local.json --out out/web-after
python -m demo_proof compare out/web-before/report.json out/web-after/report.json --out out/changes
```

旧版样例按设计返回 1，但报告正常生成；在自动化脚本中显式处理此退出码。新版样例显示一条状态变化、一条仅证据变化、一条新增和一条移除。编辑器的「两版对照」也可选择两份 `report.json` 预览，不修改原件。

退出码：0 处理完成且无失败或证据问题；1 报告含失败或证据问题，或复核发现文件差异；2 命令、格式或读写错误。明确标注的未验证不等同于生成失败。

图片 PNG/JPEG/WebP（8 MiB），视频 MP4/WebM（40 MiB），日志 UTF-8 文本（256 KiB），报告的证据合计最多 128 MiB。类型核对不保证每种视频编码可播放。例子推荐 WebM VP9。

```sh
python -m unittest discover -s tests -v
```

[MIT](LICENSE)
