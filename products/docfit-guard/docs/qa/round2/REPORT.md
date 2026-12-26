# DocFit R3 独立补齐验证（2026-12-26）
R2原包 SHA256 58e1bfc711aef50e3b7d159aab15193612cd1f47aba1e64d1c1e3d641fa89a0e；新目录隔离，原包/原源码不改。R3 JS SHA256 41fa56a15d0073d7a3edf117d5e60e9cfa1e18776bbd46a8469198e93fcdee8d。
- 复现 R2 规则冲突按钮仍可点击、缺失模型初始化卡住（baseline-r2.json）。修复规则即时禁用、OCR 初始化/参数/识别分别超时、异常/取消终止实际 Worker、阻断旧进度；通过双语报告审查修复 HTML 英文表头，增加 JSON 语言标签，UNKNOWN 原因显示。OCR 阈值/识别模式未改。
- 43/43逻辑测试通过，生产构建及21文件SHA清单通过。最终基础真实浏览器测试全部执行，英文下载实际83,319B；六个实际不同编码候选重解码、精确 bytes 与 SHA，原文件未改。
- 62项计划逐行映射见 MATRIX.md / matrix.json；全部62行取得所列范围内通过证据，不等于所有真实环境验收。未验证项单列。
- 10件真实UI队列含非法输入隔离、DIFF、活跃Worker取消、新任务继续，实际8件ZIP唯一文件名；另10件资源释放观测10/10 Worker创建终止、清空后活跃0/URL0，JS heap 5.37→10.70→4.20 MB（GC后、测试浏览器JS堆，不是整机RSS）。
- 模型拦截失败→恢复，通过；Worker load消息故障注入15.61s结束、1创建1终止，0存活；此为初始化路径；识别阶段 45 秒另行完成附测，结论见下文。键盘43次Tab实际下载，OS原生选择器由测试API供应，未测真人/屏幕阅读器。
- 最终R3 20独立语料同源回归120/120 候选内容与R2完全一致，83 EXACT/16 DIFF/21 UNKNOWN，14/20至少一候选，6 fail closed，源不变20/20，0外网请求，中位1682ms。回归不是第二个独立 holdout。报告 R2 results-r2.json、R3 results.json。
- R2物理Windows独立执行者报告：Windows NT 10.0.26300.0、Node24.12.0、Edge159.0.4402.78；准确R2 ZIP SHA及21文件校验通过，中文空格路径 start-windows.cmd HTTP200、并发第二端口EADDRINUSE exit1、无监听残留。合成 holdout-01.png 697817B→实际199335B JPEG SHA a901ca289124fcafc7ca9414caf0492aade94f51ea03037364abc5e0a705238d，EXACT92.0，人工前禁用，模拟复核再下载，原件不变。该证据只对应R2；R3实际结果见下附录。真实用户反馈不虚构。
- R3云端中文空格路径干净运行、端口冲突、实际OCR下载通过；运行版本不含node_modules依赖。外网请求拦截且0非localhost，不称物理断网。
- 录像沿用R2实际185秒操作录像，非R3重新录制；核心用户流程相同、R3额外验收有实际日志。候选包不上传GitHub、不发布。

## R3 物理 Windows 独立实测
独立执行者在真实使用者 Windows NT10.0.26300.0 / Node24.12.0 / Edge159.0.4402.78 头less新隔离 profile，使用独立 R2 副本应用已校验 SHA 1cec0ecc4c103d79f0b8e78bd8c03537a3b8b21a4e0cf65a503afc0d0996df07 的运行差分，21项最终manifest均匹配、JS SHA 41fa56a15d0073d7a3edf117d5e60e9cfa1e18776bbd46a8469198e93fcdee8d。合成 holdout-01 源697817B→实际199335B JPEG，输出SHA a901ca289124fcafc7ca9414caf0492aade94f51ea03037364abc5e0a705238d；6候选EXACT、所选EXACT92.0，人审前禁用、脚本逐区+整图确认后真实下载、原件不变。R2实际CMD路径/端口冲突与R3未修改启动脚本绑定；R3完整ZIP直接Windows解包未重复，云端独立解包复验；是真实Windows运行证据，不是真人UAT或设备全过程性能。

## 识别阶段超时补验（最终交付前）
在 R3 实际 Chromium 页面中允许真实 Tesseract load/loadLanguage/initialize/setParameters 完成，故障注入阻断 recognize job，实测 45,925 ms 结果 UNKNOWN，1个 native Worker 创建及终止、0活跃，无通过下载。撤销故障并重试：结果 EXACT、置信94.0；累计2个Worker创建/终止、0活跃；人审前下载仍禁用，0非localhost请求。证据 [recognition-timeout.json](recognition-timeout.json)，脚本 tests/qa-recognition-timeout.mjs。该测试不修改产品应用/模型/配置，最终包仅新增脚本、日志和文档说明。

## 迁入 idea-products
用户明确授权把最终 R3 加入公开点子仓库。经过公开内容检查，保留精确 dist/model 文件和 manifest、全部合成 QA 证据、设计与源码；仅移除重复 public/ocr（构建前由已校验 dist 或固定 npm 包重建），把两份历史复现脚本的个人工作路径改成项目依赖相对解析。未更动 R3 产品运行逻辑和已验证 JS 哈希，未公开实际用户材料。
迁入隔离克隆的可复现构建复验：npm ci --ignore-scripts（明确使用官方registry，离线缓存缺 zlibjs）成功；npm run build 运行校验后的OCR资源重建，生产21文件及R3 JS SHA完全一致；npm run verify、43项逻辑单测通过；真实Chromium英文OCR与下载83319B、0外部请求通过。原R3演示及证据图片保持原件。
