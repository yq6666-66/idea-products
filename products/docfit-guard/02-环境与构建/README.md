# 02-环境与构建
## 交付形态
Windows 10/11 x64 优先，本地 localhost 浏览器应用，不要求安装 Office、账号、远程服务器、模型 API。建议 Node.js 24 LTS + React/TS/Vite，锁文件固定所有依赖。提供源代码、dist、start-windows.cmd、启动说明，默认仅绑定 127.0.0.1，随机冲突需明示或让用户选择安全端口；不监听 LAN，不打开防火墙、不装系统组件。用户安装 Node 后，发行包直接运行，不需 npm install 或访问 CDN。原始开发环境与交付包分离；跨平台/macOS/Linux 仅在实际运行后承诺。
开发拟采用 npm ci / npm run dev / typecheck / lint / test / test:e2e / build / package / verify，构建后从干净目录解压运行。Node、Chrome/Edge 实际版本和 OCR 依赖待锁定。暂不创建仓库和安装依赖。

## 选型与可行性
- Canvas/createImageBitmap：浏览器解码和缩放；使用显式方向归一化，所有 ROI 基于同一归一化像素图。优先 OffscreenCanvas 在 Web Worker，必要时显式主线程回退、串行、可取消，说明限制。PNG 无 JPEG 质量参数；若编码请求不支持可能回退 PNG ([MDN](https://developer.mozilla.org/en-US/docs/Web/API/OffscreenCanvas/convertToBlob))，须以魔数和 Blob 实测判断。
- Tesseract.js 本地 Worker/WASM，首版 chi_sim/eng；随包提供经过许可核查的核心、语言数据和 worker，禁止默认 CDN、模型自动下载或远程推理。ROI 裁剪后识别并比较最终候选文件的真正解码图 ([官方 API](https://github.com/naptha/tesseract.js/blob/master/docs/api.md)；[本地安装说明](https://github.com/naptha/tesseract.js/blob/master/docs/local-installation.md))。中英混排及小字效果需真实样例测量。
- Web Crypto SHA-256 锁定来源、输出与确认事件；ZIP 使用经许可审查的本地库；JSON schema 验证。无数据库或服务端上传接口。语言/主题等非敏感偏好可本地保存，图片/OCR 不持久化。
- [createImageBitmap](https://developer.mozilla.org/en-US/docs/Web/API/Window/createImageBitmap) 方向语义须在真实浏览器验证；[Vite 构建](https://vite.dev/guide/build)。
可替代：Python/Pillow + native Tesseract 易控制编码但安装额外运行时，桌面 Electron 体积/权限增加；V1 选离线浏览器；若 local wasm 包不稳定，记录阻塞并调整方案，不擅改架构。
## 验收环境
构建环境→真实 Chromium 打包页→Windows Edge/Chrome 人机操作（待实际设备）。不以 Playwright 视口等同手机。全程记录版本、模型文件哈希、浏览器 UA、硬件级别与测试时间；网络断开从清洁缓存首次加载，OCR worker 和所有依赖均 localhost。性能指标见 07，禁止宣称跨浏览器编码字节一致。
## 复核后的打包合同
1. 生产包固定依赖 lockfile、OCR worker、核心 variants、chi_sim/eng traineddata 版本与 SHA-256，对实际使用 API、离线相对路径和再分发许可证逐一核对。启动静态服务器前检查 manifest，缺失模型显示具体错误；不回落 CDN。浏览器缓存仅允许公共静态程序与模型，不缓存输入图片/OCR/报告；不需要 Service Worker 才能离线运行。
2. Node 启动器验证路径、端口、构建清单，绑定 127.0.0.1；禁止路径穿越、目录列表、读取项目源码或其他用户文件。静态映射只针对 dist allowlist，响应 CSP、nosniff；本机服务不代表互联网公开。根路径的 WASM/worker 依赖在实际目标浏览器验证。
3. OCR 读取的是下载候选 Blob 的重新解码结果，而非编码前画布；确保无需远程语言包。对编码失败/PNG fallback 与 EXIF 的双重旋转做 M0 阻断测试。
4. 采用明确工作目录，Windows 路径空格/中文、端口冲突给友好说明。开发包有预期脚本、正式 zip 可验证 SHA/清单、仅受审的代码、示例和许可。用户下载包按 README 手动解压启动。
