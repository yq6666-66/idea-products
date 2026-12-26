# 62项计划验收逐行证据矩阵（R3）

范围：本轮云端实际 Chromium + Node 24、逻辑测试、故障注入和独立合成语料回归。PASS 表示对应断言在明确范围取得通过证据，不等于真人、物理离线、全部字体/设备或无障碍认证。R2实测失败保留在 baseline-r2.json；R3复测通过。平台未执行事项单列，不冒充通过。

| ID | 原计划验收 | 最终状态 | 实际证据 / 边界 |
|---|---|---|---|
| IN01 | 有效 JPG 和 PNG：实际类型/像素/字节与解码一致 | PASS | browser.json IN01；实际 JPEG/PNG 各一，1000×600，显示 21956/10047 B |
| IN02 | 扩展名与签名不符：拒绝/明确纠正格式而非伪装 | PASS | browser.json IN02；PNG 改名 jpg 拒绝 E_BAD_FORMAT |
| IN03 | 截断/损坏：显示解码失败、无候选 | PASS | browser.json IN03；真实截断 JPEG 拒绝 E_DECODE |
| IN04 | 0 B：拒绝 | PASS | browser.json IN04；0B 拒绝 |
| IN05 | 超文件字节上限：早期拒绝 | PASS | browser.json IN05；30MiB+1 实际 Blob 拒绝，未加入任务 |
| IN06 | 声称超 30MP 的头部：挡在完整解码前 | PASS | browser.json IN06；100000×100000 PNG 头提前拒绝 E_LIMIT |
| IN07 | APNG/多帧：首版拒绝 | PASS | browser.json IN07；PIL 真实双帧 APNG 拒绝 |
| IN08 | 非支持格式伪装：拒绝且不执行内容 | PASS | browser.json IN08；带 script 的 SVG 假 JPEG 被拒绝，非执行 |
| R01 | 200 KB vs 200 KiB：200000/204800 B | PASS | browser.json R01；UI 200000 / 204800 B |
| R02 | 输出恰好上限：PASS | PASS | domain.log max exact；整数等于上限通过 |
| R03 | 上限+1：FAIL | PASS | domain.log max+1 fails；多一字节拒绝 |
| R04 | 宽高范围边界：精确比较 | PASS | domain.log both dimension boundaries inclusive；四个越界反例及边界 |
| R05 | min>max/无效上限：选项错误，运行禁用 | PASS | baseline-r2.json 失败；browser.json R05修复后矛盾规则禁用及即时提醒 |
| R06 | 仅 JPEG 却返回 PNG：FAIL，不改后缀冒充 | PASS | extra.json R06/ENC04；运行时强制 PNG fallback，候选为 0 |
| R07 | 固定尺寸不同比例：冲突提示或无可行方案 | PASS | domain.log impossible dims；精确非同比例 100×100 对 1000×500 无候选 |
| R08 | 透明 PNG→JPEG：未明确底色不给通过 | PASS | browser.json R08；实际带透明像素 PNG 未许可拒绝，许可后生成 |
| ENC01 | 逐候选记录源哈希：全由原图产生 | PASS | extra.json ENC01/03/05/06/07；六个实际候选 SHA；代码审查 generate 唯一原图 bitmap、候选 sourceHash，domain.log source stale |
| ENC02 | EXIF 6/8：方向只规范化一次，输出存储像素一致 | PASS | browser.json ENC02/ROI03；EXIF 6、8 实际源方向正常化且下载重解码1000×600 |
| ENC03 | 横竖图等比缩放：至多整数像素舍入误差 | PASS | extra.json ENC01/03/05/06/07；六实际文件含1000×600、850×510，比例误差阈值内 |
| ENC04 | 编码回退 MIME：签名检测而非信任请求 | PASS | extra.json R06/ENC04；改变 canvas 返回 MIME，签名判定拒绝 |
| ENC05 | 重解码输出：真实尺寸验证 | PASS | extra.json ENC01/03/05/06/07；6/6下载文件二次 decode |
| ENC06 | Blob 字节测量：明确实际字节、不使用估算 | PASS | extra.json ENC01/03/05/06/07；6/6文件字节与UI整数完全一致 |
| ENC07 | 同源压缩多次：原文件 SHA 不变 | PASS | extra.json ENC01/03/05/06/07；原 SHA 6c52addb... 保持不变；holdout 20/20 |
| ENC08 | 非单调/预算截断：显示已试次数，不断言全局无解 | PASS | domain.log grid bounded + core-e2e.log impossible limit，UI明确有限搜索未找到 |
| ROI01 | 缩放/窗口变更：归一化区域不变 | PASS | browser.json ROI01；实际2×缩放和窗口900×700后数值不变 |
| ROI02 | 非整数比例：预期 floor/ceil 坐标 | PASS | domain.log integer crop；实际JS floor/ceil浮点边界，见测试 |
| ROI03 | 旋转源图：区域对应真实原/候选方向 | PASS | browser.json ENC02/ROI03；两种EXIF方向源真值EXACT且下载方向正确 |
| ROI04 | 贴边/最小区域：夹紧或提示太小 | PASS | domain.log edge clipping + browser.json ROI04/ROI05；过小块 UNKNOWN，禁止下载 |
| ROI05 | 空/越界框：拒绝保存 | PASS | browser.json ROI04/ROI05；空框/越界框阻止运行 |
| ROI06 | OCR 原图建议错误：用户确认参考后才可运行 | PASS | browser.json ROI06/ST05/OUT04；真实 OCR建议后未经人确认不能生成；domain.log no source confirmation |
| ROI07 | 修改参考/区域：旧候选审批失效 | PASS | browser.json ROI06/ST05/OUT04；编辑或切换撤销审批 |
| OCR01 | 真实中文区域：用固定真值核对，不以 OCR 自己作标签 | PASS | holdout-regression.json、holdout/results.json；12张中文/混排中9张至少一EXACT；不称全部识别正确 |
| OCR02 | 英文区域：匹配并标证据 | PASS | core-e2e.log M0真实英文字串并实际下载；holdout英文/数字5/8至少一EXACT |
| OCR03 | 000123：前导零不能丢 | PASS | core-e2e.log CODE 000123，实际保留前导0；domain.log |
| OCR04 | O/0 I/1：不自动混同 | PASS | domain.log strict preserves O and 0、holdout真实混淆例12/13 fail-closed |
| OCR05 | 缺一个字符：DIFF | PASS | domain.log OCR05 + extra.json OCR05/OCR08；实OCR参考少一位 DIFF |
| OCR06 | 字词低置信或输出缺置信：UNKNOWN | PASS | core-e2e.log 中文样本置信18.0 UNKNOWN；domain.log missing/low confidence |
| OCR07 | 模型缺失/OCR 超时：UNKNOWN，不能通过 | PASS | baseline-r2.json 模型缺失卡住，browser.json OCR07/ST07 修复后拦截模型 UNKNOWN，恢复后 EXACT；extra ST03 |
| OCR08 | 两张都被 OCR 同样误识别：与确认真值仍不匹配，人眼关卡独立 | PASS | domain.log OCR08 以显式独立真值模拟原图和候选相同误识别，仍DIFF；extra 实OCR错真值拒绝 |
| ST01 | 无通过候选：有限尝试已结束并注明 | PASS | core-e2e.log 1B不可能限制不输出；domain.log bounded grid |
| ST02 | 运行中取消：旧进度/审批无更新 | PASS | browser.json E204/ST02/ST04；真实 Worker 活跃时取消，批次中取消不导出 |
| ST03 | Worker 卡死：超时终止并释放，可重试 | PASS | extra.json ST03；故障注入吞 Worker load 消息，15.61s结束且1创建/1终止/0活跃，UNKNOWN；recognition-timeout.json：实际模型初始化后故障注入吞 recognize job，45.925s UNKNOWN，1/1 Worker终止；恢复第二次任务EXACT94.0，2/2终止、0活跃 |
| ST04 | 旧 runId 迟到：被拒绝 | PASS | browser.json E204/ST02/ST04 取消后继续新任务，8个正确选项、无过期数据；domain.log run stale |
| ST05 | 改规则后点击旧下载：禁用 | PASS | browser.json ROI06/ST05/OUT04 修改最大字节后审批 UI 清空；core-e2e negative |
| ST06 | 重复点导出：不重复产生同任务导出或混乱状态 | PASS | browser.json ST06 同一事件循环两次点击仅一个下载，非禁止有意后续重下载 |
| ST07 | 模型恢复后重试：新 runId，旧状态不冒用 | PASS | browser.json OCR07/ST07 模型失败后恢复真实OCR，2创建/2终止/0活跃 |
| OUT01 | 硬失败即使 OCR 一致：无验收下载 | PASS | domain.log hard fail + browser.json R08 实际不许可无候选，编码 fallback 无候选 |
| OUT02 | OCR EXACT 人工未确认：无验收下载 | PASS | holdout/results.json 120/120 人工确认前禁用 + M0人工模拟门槛 |
| OUT03 | OCR UNKNOWN/DIFF：无验收下载，即便用户尝试确认 | PASS | core-e2e.log mismatch/中文UNKNOWN，browser模型缺失不能下载 |
| OUT04 | 切换候选/修改 ROI：确认不能转移 | PASS | browser.json ROI06/ST05/OUT04 切换候选或编辑撤销人审 |
| OUT05 | Blob/hash 不一致：阻断下载 | PASS | browser.json OUT05 注入错误 digest，实际 E_HASH_MISMATCH 阻断 |
| OUT06 | 部分通过的批次：明示仅勾选合格项、同名安全消重 | PASS | browser.json E204/ST02/ST04 10任务含失败取消，8个通过项唯一名实际ZIP，字节检查 |
| OUT07 | 导出失败匿名报告：不包含源文件名/文本/ROI 内容/文件指纹 | PASS | browser.json E206/E208 / core-e2e.log report 检查，真实隐私字段无名称/文本/指纹 |
| E201 | 实际浏览器成功闭环：读取下载文件再核对硬规则与哈希 | PASS | core-e2e.log 实际English导出83319 B；extra.json六下载重解码及哈希；R2独立中文真实下载 |
| E202 | 不可能/失败闭环：保留源、没有假成功 | PASS | core-e2e.log 1B/Mismatch关闭通路，实际源哈希未变见extra/holdout |
| E203 | 双语切换：无丢任务、界面标签/报告匹配 | PASS | resources.json 两种语言HTML表头、JSON language/labels；语言切换任务保留 |
| E204 | 10 个文件批次：失败隔离、取消、资源回收和状态正确 | PASS | browser.json 十件批次、8个通过，资源 resources.json 10/10 Worker终止、0URL残留；JS heap 5.37→10.70→4.20 MB（非整机RSS） |
| E205 | 离线冷启动：真实 OCR，全部资源本地，无外网 | PASS | core-e2e.log M0新浏览器context真实OCR，外网请求拦截且0非localhost；实际本地资源冷加载；物理断网未测 |
| E206 | 异常刷新/重启：无真实材料持久化残留，不宣称恢复会话 | PASS | browser.json E206/E208；刷新前 Storage/IDB/Cache 皆空，刷新任务0；浏览器刷新而非物理机器异常断电 |
| E207 | 键盘操作/焦点：可独立完成标区/确认/导出 | PASS | extra.json E207；实际43次Tab键切换/录入/确认/下载15845B；文件选择由fixture API提供，不称OS文件选择器或屏幕阅读器验收 |
| E208 | 恶意文件名和文字：不注入、归档名安全、隐私报告 | PASS | browser.json E206/E208 恶意名称/参考实际React渲染不执行、报告脱敏；domain.log safe basename/reserved |
| E209 | 解包到中文空格路径、端口冲突：可启动或明确阻塞，包清单正确 | PASS | clean-runtime.log + port-conflict.log R3中文空格路径运行/21清单/端口冲突exit1；R2实际Windows中文空格路径CMD/端口冲突通过，R3实际Windows独立副本全部21清单验证后Edge真实OCR下载通过；同脚本未修改 |

## 另列未验证范围（不计入62条的自动化断言）
- 真实本人操作、屏幕阅读器、物理断网/断电、真机8GB资源压测和全部平台：UNVERIFIED。
- Worker初始化15秒与识别阶段45秒均已真实故障注入通过，活跃Worker取消与恢复也通过；其他尚未构造的异常调度不自动继承通过。
- R3最终冻结运行文件物理Windows已通过独立执行者实测（R2原包 + 精确运行差分重建21文件），完整R3大 ZIP 在Windows的直接解压未再执行；非真人。
- OCR全局统计校准/普适准确率：UNVERIFIED。独立20样本、83 EXACT/16 DIFF/21 UNKNOWN，6张没有合格候选属正确失败；无误放仅限此样本。
- Main-thread Canvas串行 fallback 与原Worker设计差异仍保留，未把JS heap当整进程资源。
