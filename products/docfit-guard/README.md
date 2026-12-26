# DocFit Guard · 压小不压糊
## V1.0 Snapshot / 候选版本
离线 JPG/PNG 上传材料压缩和关键文字验收。本地浏览器，严格限制实际文件字节/格式/像素、人工确认原图参考、实际候选 OCR 匹配且置信门槛满足后逐区+整图人工确认，最后重新校验哈希才允许下载。无上传接口或账号。不代表官方审核结果。

### Windows 运行
1. 解压到独立目录，安装 Node.js 24 LTS（本包实际使用 Node 24.24.0）。
2. 双击 start-windows.cmd 或运行 node scripts/serve.mjs。
3. 打开 http://127.0.0.1:4174；关闭启动窗口停止。地址被占用时终止后设置 PORT 再启动。
4. 模型及 Worker/WASM 随生产包提供；无需联网。关闭或刷新即清除任务（图片原件不动）。

### 体验
可用虚构演示图，选择数字区域，设置识别语言 English、输入 CODE 000123 并确认参考；允许白底后生成候选。检查各区及完整图后下载。OCR UNKNOWN/DIFF 只能预览，不允许通过下载。批量操作逐件准备和勾选导出，匿名 JSON/HTML 报告不含文字、原始文件名、图像或指纹。原始文件复用必须由用户明确允许，可能保留元数据。
English UI available; OCR model uses confidence floor 65 (provisional conservative guard, not a probability or independently calibrated threshold). Local English roundtrip demonstrated, Chinese clean holdout 9/12 files have a machine-EXACT candidate, and one Chinese actual download verified; the Chinese development sample remains correctly blocked by low confidence. Independent holdout: 14/20 files have a candidate, not all files pass. Broader reliability remains unverified.

### 开发与验证
npm ci; npm run build; npm test. Browser tests use project-local Playwright and @sparticuz/chromium in Linux (if /tmp/chromium absent, use executablePath() from package). In one terminal: node scripts/serve.mjs; in another: node tests/m0.mjs, node tests/negative.mjs, node tests/zh-debug.mjs. In isolated command environment keep server and test in same execution. Physical Windows Edge local startup and one Chinese OCR/download smoke case have now passed (see R3 evidence); broad browser/platform compatibility and genuine human acceptance remain unverified.
[定稿计划](README-方案.md) · [验收记录](docs/qa/report.md) · [第三方说明](licenses/NOTICE.md)

[实现架构](docs/architecture.md) · [真实用户体验待验表](docs/ux/feedback.md) · [复盘及面试提纲](docs/retrospective.md)

### 实际演示
[185 秒真实浏览器操作录像](docs/qa/demo.mp4)（脚本操作、无音轨），[独立 20 样例报告](docs/qa/holdout/REPORT.md)；两个同名材料批量 ZIP、取消、导出竞态及干净目录实测记录均见验收报告。该 R2 录像在云端浏览器实际录制，非 R3 重新录制、非真人 UAT；R3 最终 62 条矩阵与 Windows 实测见下节。

## R3 立即补齐验收
[62条逐项证据矩阵](docs/qa/round2/MATRIX.md) · [新增实测与修复报告](docs/qa/round2/REPORT.md)。实际43项逻辑检查、生产包完整性、真实浏览器边界/初始化及识别超时故障注入/十件批量/键盘/隐私/同语料回归通过。R2物理Windows脚本实测通过；相同R3运行文件在真实Windows的Edge局部OCR及导出复验通过（21文件SHA完全一致，非真人验收）。仍不代表官方受理或全部设备/字体适用。

### 点子仓库版
本目录为经验证 R3 运行文件与可构建源码，原始项目代码适用点子仓库根目录 MIT 许可范围，第三方 OCR/模型/字体等按各自许可，详见 [licenses/NOTICE.md](licenses/NOTICE.md)。仓库未创建独立发行标签。离线运行无需 npm 安装；重新构建需先 npm ci，然后 npm run build 自动准备 OCR 资源。为避免重复提交约48MB资产，public/ocr 由已校验 dist/ocr（或固定 npm 资产）生成，不纳入仓库。
