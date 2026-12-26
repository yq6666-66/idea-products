# 09-技术文档
## 数据类型（提案，尚无代码）
Source {id, sha256, detectedMime, actualBytes, orientedWidth, orientedHeight, orientationApplied, alpha, blobRef}
ConstraintRule {id, revision, maxBytes, mimeAllowlist, widthRange, heightRange, exactWidth?, exactHeight?, preserveAspect:true, jpegBackground?:userChoice}
Region {id, revision, sourceId, u0,v0,u1,v1, kind:"strict-code"|"text", expectedText, confirmed, lang:"chi_sim+eng"|"eng"} 坐标在归一化后的源图 [0,1]，左闭右开，输出映射 floor(start)/ceil(end)、夹紧；不得静默裁掉区域。
Candidate {id, runId, sourceId, ruleRevision, regionRevision, blobRef, actualMime, bytes,w,h,sha256, scale, codecParams, hardResult, ocrResults, reviewState}; OCRResult {regionId,status, rawText(内存), normalizedText(内存), confidence?, engine/modelVersion, diff, reason}。
Approval {candidateId, candidateSha256, sourceSha256, ruleRevision, regionRevision, perRegionReview, wholeImageConfirmed, reviewedAt}; 只有技术硬限制通过且所有 ROI 真值确认、用户核验最终图才允许 approved export；差异明确存在不得被标为机器匹配，人工判断与机器结果独立留证。未知或低置信可要求重试；V1 机器逐区一致（且无缺失/低置信）并人工逐区与整图确认才能入已验收集合。UNKNOWN/DIFF 候选仅预览，不支持下载绕过。若未来考虑人工核验未知作为独立模式，需要重新批准。若原图已合规则仍审区域和元数据。
## 状态机
EMPTY → SOURCE_READY → RULE_READY → REFERENCE_READY → RUNNING → CANDIDATES_READY → REVIEW_READY → MANUAL_APPROVED → EXPORTED；可从 running 取消/错误，允许重试；编辑规则、区域、原图或更换候选使审批失效并递增 revision（来源变更新 id）；过期 worker 的 runId/revision 不匹配直接丢弃，禁止污染。
判断维度：hard ∈ {PASS,FAIL,UNKNOWN}（字节整数与真实 format/尺寸）；ocr ∈ {EXACT,DIFF,UNKNOWN} 逐区；human ∈ {PENDING,CONFIRMED,REJECTED}。EXACT 不是认证，不掩盖未知。没有 ROI 或未确认真值不得出验收标签。取当前候选真实 Blob 重算签名/尺寸/字节与 hash，只有与审批绑定相等才下载。

## 候选算法
构造清晰度优先有限参数网格（允许的 resize 尺寸、JPEG 质量，PNG 无质量参数），先尝试原图在合规情况、再对原图解码的同一画布缩放，绝不以旧候选再编码；尺寸范围保比例，不自动裁切/拉伸。对全部实际编码结果记录 blob.type/魔数/尺寸/bytes。保留硬通过候选，利用像素尺度、质量参数作为排序辅助，不当作画质结论。对优先候选按 ROI 真实解码进行 OCR。重复 hash 去重；实际预算用尽标“本次搜索未找到”。若需自定义目标，用户主动改限额/候选网格记录后再运行。大小改动非单调避免纯二分假设。
从最终候选映射 ROI 时不生成式增强；必要的观察放大仅预览显示或明确 OCR 输入预处理，不改变最终文件内容。严格编号逐字符，保留大小写、标点、前导零、相似字母数字，不作模糊自动纠正。文本去除 OCR 末尾换行、处理明确无意义换行可通过可见策略；中文全角/半角转换不默认等同，用户可选择并明确展示；参考字符串必须由人确认。置信度仅诊断信号，未校准不能当概率，低置信或缺模型/空文本为 UNKNOWN。报告机器结果与人工确认分列。
## Worker 消息 / 错误码
{type, runId, fileId, revision, payload}；request/PROGRESS/RESULT/ERROR/CANCELLED；不传真实文字到日志。错误代码 E_BAD_FORMAT、E_LIMIT、E_DECODE、E_RULE_CONFLICT、E_UNSUPPORTED_FORMAT、E_ALPHA_POLICY、E_ROI、E_OCR_UNAVAILABLE、E_TIMEOUT、E_STALE、E_NO_CANDIDATE、E_HASH_MISMATCH、E_EXPORT。所有失败可定位文件/区域匿名 ID，恢复策略见 03/05。
## 后续接口
本地规则模板只含硬限制/匿名标签，不含个人真值；未来 PDF 支持时须单独定义页身份、页数、数字签名与可搜索层完整性，不以照片方案直接套用。CLI 需要另立输入/输出合同、退出码与人确认方案。
## 复核后的关键判定和生成契约
- hard PASS 的必要条件：实际文件签名在允许集合、实际存储像素/头部与二次解码一致、字节 ≤ maxBytes、宽高满足全部区间、比例约束满足整数像素±1舍入、不含未经允许的 alpha 合成。输入 EXIF 方向非 1 先规范化；不生成伪装扩展。原图候选仅在方向可用/规则满足且用户明确接受原有元数据时可选。
- ROI 每文件 1–5 个；确认真值须人工录入或核准原图建议。根据实际候选方向一致的宽高映射像素矩形；不裁剪成虚拟输出文件，裁区仅供 OCR。边界/极小像素区域明确 UNKNOWN。参考内容/区域、语言、严格/文本策略任一变化递增 revision。
- 严格模式保留字母大小写、数字与前导零、空格和标点；去除 OCR 末尾制式换行的行为必须可复现并显示。文本换行策略用户显式选择，默认严格。不将全角半角、异体字/相似形等自动等价。置信度不是概率，需在独立语料上检查；根据真实 OCR 固定版本返回的 word 数据取最弱关键 token/region，任何 key token 缺失置信、低于校准阈值或 OCR 失败时 UNKNOWN；若未找到可校准阈值则不宣称自动匹配，阻塞 M0/调整方案。不能用平均值遮蔽关键字。EXACT 必须比较用户确认原文，不是只比原图 OCR 与压缩 OCR。
- 候选生成：有限尺度档包含规则推导的临界尺寸、原分辨率与合规缩放候选；JPEG 质量格点，PNG 仅尺寸与支持的固定编码配置。预算24，真实字节测量和 hash 去重后筛选最多6，为每个实际合规候选列出 OCR/未测。排序严格优先可行证据，其次保持分辨率、质量/体积；参数不是清晰度保证。无需强行追求最小文件，优先保真。最适值未证明全局最优。
- 审批冻结 candidateSha256+sourceSha256+ruleRevision+regionRevision+runId 及全部机器、人审结果，复验导出 Blob 不匹配即 E_HASH_MISMATCH。正常导出 ZIP 使用当前清单的每个通过项及安全唯一基名，导出前展示清单；不混入匿名报告的原始私有引用。
- 资源生命周期：每次只处理一张活跃源，不留多张解码位图；释放暂存候选、URL、bitmap、OCR workers，保留实际待验收 Blob。刷新或关闭即失去任务；真实文件没有被移动删除。
