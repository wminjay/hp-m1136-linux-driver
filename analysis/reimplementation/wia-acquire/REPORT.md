# WIA2 平板采集、BMP 与应用流接线

## RAW 线稿与灰度的位深选择

基线为 `54ccb72`。RAW 的线稿和 8 位灰度同用 `WIA_DATA_GRAYSCALE`。采集器现在读取扫描项当前的 `WIA_IPA_DEPTH` 决定输出 1 位或 8 位，随后将实际位深写入传输上下文和 RAW 头。读取失败、属性缺失或位深无效时，在取应用流及发送 USB 请求之前返回错误。旧版依赖传输上下文的位深，两种错配均已复现。[实现](../../../driver_reimplementation/native/wia_acquire.c) · [旧版复现](../../../toolchain/windows-driver-lab/wia-raw-depth.uwc8xe/baseline-failures.txt) · [Microsoft RAW 属性契约](https://learn.microsoft.com/en-us/windows-hardware/drivers/image/property-validation-for-raw-format-transfers)

Mac 的优化版和 ASan/UBSan 版各通过 118 个采集场景与 54 份独立图像解码。Pi ARMv6 优化版也通过同样的采集和图像核对。12 项 USB 夹具回归通过。0.2.0.9 双架构未签名候选已构建，变更为 INF 版本和两个微型驱动 DLL。候选 ZIP 的 SHA-256 为 `13673c072c3279ae259ca70cc247ecedc56b310de5bed540529bfe7989af1a2e`。新版测试签名和驱动存储回滚已通过。完整 Windows WIA 服务、应用下载和实体扫描待验收。[测试签名](../wia-installation/REPORT.md#0209-测试签名与驱动存储回滚)[主机回执](../../../toolchain/windows-driver-lab/wia-raw-depth.uwc8xe/host-tests.log) · [Pi 回执](../../../toolchain/windows-driver-lab/wia-raw-depth.uwc8xe/pi-tests.log) · [候选 ZIP](../../../toolchain/windows-driver-lab/wia-raw-depth.uwc8xe/package/m1136-wia-scanner-unsigned.zip)

x86 和 x64 WinPE 用实际 USBSCAN 和应用 IStream 接收虚拟设备的 150 dpi、3×2 灰度帧。探针向线稿传入旧的 8 位上下文，向灰度传入旧的 1 位上下文，两份流仍各按当前项属性生成 88 字节，并核对头、通道、每个像素和填充。两架构也通过跳过、取消、BMP 和彩色 RAW 回归，各确认五次 RELEASE。x64 初试在普通 WinPE 未发现扫描接口，在一次性平面 WinPE 快照中启用测试签名并重启后通过。两个来宾使用探针提供的 WIA 属性服务替身，两次测试退出码均为 0。[x86 回执](../../../toolchain/windows-driver-lab/wia-raw-depth.uwc8xe/result-x86.png) · [x64 回执](../../../toolchain/windows-driver-lab/wia-raw-depth.uwc8xe/flat-result.png) · [x86 USB 记录](../../../toolchain/windows-driver-lab/wia-raw-depth.uwc8xe/fixture-x86.log) · [x64 USB 记录](../../../toolchain/windows-driver-lab/wia-raw-depth.uwc8xe/fixture-x64-flat.log)

## 从 Windows 应用验收单通道 RAW

完整 Windows 验收脚本新增 `-CaptureRaw -RawDepth 1` 和 `-CaptureRaw -RawDepth 8`。两种模式通过 WIA 2 先读取 RAW 的 RGB 默认状态，再选择灰度类型和实际位深，回读通道向量并下载到 IStream。75×75 像素的线稿和灰度分别应有 12 和 76 字节的行跨度，应用核对 RAW 头、行填充和线稿末字节的空位，并恢复 BMP 属性。主机 `--wia-raw-depth` 核对请求位深、像素变化、USBSCAN 绑定和回滚。[来宾验收命令](../print-signing/WINDOWS-LAB.md) · [WIA 2 客户端](../print-signing/WiaRawProbe.cs) · [主机核验](../../../tools/verify_windows_evidence.py)

Mac PowerShell 用 ISO 读回脚本分别调度两种合成采集，拒绝和滤镜调色、取消或跳过重试混用。用实际 C# 校验器和 PowerShell 导出路径核验 980 字节和 5,780 字节两份合成 RAW，主机拒绝位深错配、无变化像素、非零填充及线稿未用位。40 项相关主机回归通过。合并介质重新读回 91 个文件，完整 Windows 的 WIA 服务和实体扫描仍待验收。[调度回执](../../../toolchain/windows-driver-lab/wia-raw-depth-acceptance.MiY2Tw/dispatch-model.txt) · [1 位核验](../../../toolchain/windows-driver-lab/wia-raw-depth-acceptance.MiY2Tw/verify-depth1.json) · [8 位核验](../../../toolchain/windows-driver-lab/wia-raw-depth-acceptance.MiY2Tw/verify-depth8.json) · [新版验收 ISO](../../../toolchain/windows-driver-lab/wia-raw-depth-acceptance.MiY2Tw/full-acceptance/m1136-windows-acceptance.iso)

## WinPE 经 USBSCAN 的 WIA BMP 与 RAW 流

x86 和 x64 WinPE 均加载同架构 Microsoft USBSCAN，x64 沿用隔离快照中已验证的测试签名包。探针核对唯一在场的扫描接口属于虚拟 USB 夹具，然后将实际重叠文件和事件句柄交给复刻的 WIA 采集层。WinPE 缺少 WIA 服务，探针提供五个属性 API 和应用侧回调。真实 Windows BSTR、PROPVARIANT 清理及 `CreateStreamOnHGlobal` 创建的 IStream 通过复刻 Win32 适配器使用。[原生探针](../../../test_wia_usb_win32.c) · [USBSCAN 装载](../scan-win32/REPORT.md)

同一句柄依次执行两次 150 dpi、3×2 平板采集，生成 78 字节 BMP 和 104 字节 WIA RAW。探针核对头字段、底向上 BGR 与顶向下 RGB、行填充和返回的 WIA 元数据。两个调用的进度达 100%，应用回调和 IStream 引用释放，无未结算的采集状态。两架构的总线各包含两次完整 GET、LOCK、SET、START、图像和 RELEASE。完整 Windows 的 COM 微型驱动注册、WIA 服务、应用入口及实体扫描仍待验收。[x86 回执](../../../toolchain/windows-driver-lab/wia-usb-fixture/probe-x86.png) · [x64 回执](../../../toolchain/windows-driver-lab/wia-usb-fixture/probe-x64.png) · [x86 USB 记录](../../../toolchain/windows-driver-lab/wia-usb-fixture/usb-x86.log) · [x64 USB 记录](../../../toolchain/windows-driver-lab/wia-usb-fixture/usb-x64.log)

复现时用 `tools/build_wdf_path_win32.py` 构建双架构探针，以 `--scan-page` 启动夹具。在隔离 WinPE 加载对应架构的 USBSCAN 后执行 `ews-usb-<架构>.exe --wia-scan`。

## WIA 跳过平板项

### WinPE WIA 跳过、取消和重试

沿用原生 USBSCAN 验收，同一探针新增 `GetNextStream` 返回 `WIA_STATUS_SKIP_ITEM` 和进度回调返回 `S_FALSE` 两个用例。双架构的跳过均返回 `S_OK`，无进度回调，也无 ASP 命令。取消均在第二次进度回调触发。两份夹具日志均记录 START2、CANCEL3 和 RELEASE1，夹具以 ABORT4 回复取消。两种用例都通过 IStream 末尾位置及零字节读取确认输出为空，回调引用和采集占用释放。初版探针对空流读取限定了单一成功返回值，最终改用流长度和实际读取字节验证。[x86 回执](../../../toolchain/windows-driver-lab/wia-usb-callback/current-x86.png) · [x64 回执](../../../toolchain/windows-driver-lab/wia-usb-callback/probe-x64.png)

原 USBSCAN 句柄紧接着完成 BMP 和 RAW 采集，两条成功路径的图片和回调回读均通过。WinPE 仍由探针提供 WIA 服务属性和应用回调。完整 Windows WIA 服务与实体取消待验收。[x86 USB 记录](../../../toolchain/windows-driver-lab/wia-usb-callback/usb-x86.log) · [x64 USB 记录](../../../toolchain/windows-driver-lab/wia-usb-callback/usb-x64.log)


`0.2.0.8` 处理取流时的 `WIA_STATUS_SKIP_ITEM`。单页平板请求在采集前收到跳过就结束当前项并返回 `S_OK`。应用取消仍返回 `S_FALSE`，失败 HRESULT 保留。取流、回调接口查询或进度通知返回未定义的成功值时会报 `E_UNEXPECTED`。如果取流或回调接口查询在非 `S_OK` 时同时交出指针，驱动保留未确认的引用并阻断后续使用。[GetNextStream 契约](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wiamindr_lh/nf-wiamindr_lh-iwiaminidrvtransfercallback-getnextstream) · [Microsoft 扫描示例](https://github.com/Microsoft/Windows-driver-samples/blob/main/wia/ProdScan/ScanJobs.cpp) · [实现](../../../driver_reimplementation/native/wia_acquire.c)

旧版复现跳过状态上冒及两处未定义成功码被当作采集结果。新版在跳过后核对零 USB 请求、零应用写入和已释放的应用资源，随后在同一会话中生成并独立解码完整 BMP。主机通过 29 项相关测试，优化版和 ASan/UBSan 分别覆盖 113 个采集场景和 52 份生成图像。完整 Windows 服务中的跳过和连续下载待验收。[旧版复现](../../../toolchain/windows-driver-lab/wia-stream-skip.ycT37U/baseline.txt) · [主机回归](../../../toolchain/windows-driver-lab/wia-stream-skip.ycT37U/host-tests.txt)

x86 和 x64 未签名候选已重建，签名工具与合并验收 ISO 分别通过 30 和 87 个文件的读回核对。合并 ISO SHA-256 为 `66f9383cd31876e49deec3662dba868a1c5543cbfb6139e9c2e319ce1fccb1d7`。[候选 ZIP](../../../toolchain/windows-driver-lab/wia-stream-skip.ycT37U/package/m1136-wia-scanner-unsigned.zip) · [验收 ISO](../../../toolchain/windows-driver-lab/wia-stream-skip.ycT37U/acceptance/m1136-windows-acceptance.iso)

Pi ARMv6 32 位通过九个优化版合成场景，涵盖跳过及重新下载、取消、异常状态和未确认引用。实体设备仍在原 USB 地址，扫描占用仍为 5 字节。[Pi 回归和连接状态](../../../toolchain/windows-driver-lab/wia-stream-skip.ycT37U/pi-tests.txt)

### 从 Windows 应用验收跳过后重试

`-CaptureSkipRecovery` 在同一个 WIA 平板对象上依次执行两次下载。首次请求返回 `WIA_STATUS_SKIP_ITEM`，探针核对 `S_OK`、一次取流、未创建目标流、零编码进度、零报告字节和一次结束通知。第二次留下 17,180 字节的 RAW BGR 图像，核对流结束字节、图像结构和属性恢复。主机的 `--wia-skip-recovery` 还核对候选滤镜摘要、USBScan 绑定与回滚。应用回执记录流和回调，USB 命令级证据来自独立采集模型。[Windows 操作说明](../print-signing/WINDOWS-LAB.md) · [主机核验](../../../tools/verify_windows_evidence.py)

新 ISO 读回 87 个文件，SHA-256 为 `037ad63afead57c4fdff4cc9b85f38017f79da0b7cfa7c1b87c02f79853ea9c7`。读回的 C# 探针通过七个跳过回调场景和既有取消场景，PowerShell 模型通过参数分派、缺回执时回滚及既有捕获流程。主机接受完整合成导出，拒绝错误 HRESULT、跳过时报告字节、缺少跳过记录、缺少 USBScan 绑定和常规 RAW 回执。完整 Windows 与实体扫描待验收。[验收 ISO](../../../toolchain/windows-driver-lab/wia-skip-acceptance.2RCrQL/acceptance/m1136-windows-acceptance.iso) · [回调验证](../../../toolchain/windows-driver-lab/wia-skip-acceptance.2RCrQL/skip-callback-model.txt) · [绑定验证](../../../toolchain/windows-driver-lab/wia-skip-acceptance.2RCrQL/binding-model.txt) · [合成回执核验](../../../toolchain/windows-driver-lab/wia-skip-acceptance.2RCrQL/verify-good.txt)

## WIA 取消与设备中止的返回值

应用发来的取消请求以采集层的终态为准。已确认的取消返回 `S_FALSE`。如果设备已完成采集，应用仍可在图像写入前取消。设备主动 ABORT 后才到达的应用取消或回调错误不能覆盖设备错误。设备在收到 CANCEL 后失去响应时，驱动只回收应用流和回调，保留待确认的 USB 端口状态并拒绝在同一状态上再次采集。[WIA 返回值实现](../../../driver_reimplementation/native/wia_acquire.c) · [Microsoft WIA 采集接口](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wiamindr_lh/nf-wiamindr_lh-iwiaminidrv-drvacquireitemdata)

两项设备主动中止的竞态在旧版复现。新版合成链路还覆盖正常结束后应用取消，以及已发出 CANCEL 但未收到响应。主机 30 项相关回归通过。`0.2.0.4` 的 x86 和 x64 微型驱动已重建，签名工具 ISO 和合并验收 ISO 分别读回 30 和 83 个文件。合并 ISO SHA-256 为 `2162c232a2432a582737e455fedcaa6af7efce7a7157ced334d8d5fb82c646dc`。完整 Windows 的 USB 回执与恢复待实机验证。[旧版复现](../../../toolchain/windows-driver-lab/wia-cancel-outcome.qKH5SV/baseline-regression.txt) · [未签名候选包](../../../toolchain/windows-driver-lab/wia-cancel-outcome.qKH5SV/package/m1136-wia-scanner-unsigned.zip) · [新版验收介质](../../../toolchain/windows-driver-lab/wia-cancel-outcome.qKH5SV/acceptance/m1136-windows-acceptance.iso)

Pi ARMv6 通过 107 个合成采集场景和 51 幅图像的独立解码。主机用新版微型驱动的摘要通过合成取消恢复回执核验。Pi 上的打印机仍使用原 USB 地址，实体扫描占用仍在。[Pi 测试](../../../toolchain/windows-driver-lab/wia-cancel-outcome.qKH5SV/pi-tests.txt) · [回执核验](../../../toolchain/windows-driver-lab/wia-cancel-outcome.qKH5SV/verify-updated-receipt.txt)

## WIA 活动采集时取消

借用 USBSCAN 端口的采集层在收到 START 确认、扫描仍活动时报告该状态。WIA 首次观察到此状态便向应用报告零进度，无需等待 100 毫秒或完整图像行。应用返回 `S_FALSE` 时走既有设备 CANCEL 路径。合成回归把时钟固定在 100 毫秒以内，核对 START 回执后、完整图像帧到达前发出 CANCEL，再核对 ABORT、RELEASE 和空应用流。随后用同一个微型驱动状态、设备和事件句柄重扫，并独立解码新 BMP。旧版在该模型中等到图像帧读完才发出 CANCEL。[WIA 状态实现](../../../driver_reimplementation/native/wia_acquire.c) · [借用端口实现](../../../driver_reimplementation/native/scanner_capture_port_win32.c) · [Microsoft 取消回调](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wiamindr_lh/nf-wiamindr_lh-iwiaminidrvtransfercallback-sendmessage)

主机 30 项相关回归通过。`0.2.0.3` 候选重建 x86 和 x64 微型驱动，沿用 `0.2.0.2` 滤镜。签名 ISO 读回 30 个文件，合并验收 ISO 读回 83 个文件，合并 ISO SHA-256 为 `90d40a3a44b09a17f7cc541143e24b2558c9d4c8970e1a82bdca9ba00802d231`。完整 Windows 的实机回调与 USB 取消待验收。[旧版复现记录](../../../toolchain/windows-driver-lab/wia-active-cancel.kj9uZ8/baseline-regression.txt) · [未签名候选包](../../../toolchain/windows-driver-lab/wia-active-cancel.kj9uZ8/package/m1136-wia-scanner-unsigned.zip) · [新版验收 ISO](../../../toolchain/windows-driver-lab/wia-active-cancel.kj9uZ8/acceptance/m1136-windows-acceptance.iso)

Pi ARMv6 通过 103 个合成采集场景并独立解码 51 幅 BMP 或 RAW。新版介质导出的合成编码取消回执也通过核验，绑定新的微型驱动摘要。Pi 仍显示原 USB 地址和扫描占用，本轮没有实体扫描。[Pi 测试结果](../../../toolchain/windows-driver-lab/wia-active-cancel.kj9uZ8/pi-tests.txt) · [新版回执核验](../../../toolchain/windows-driver-lab/wia-active-cancel.kj9uZ8/verify-updated-receipt.txt)

## WIA 客户端取消与重新下载

`-CaptureCancelRecovery` 使用现有 75 × 75 RAW BGR 配置。第一次 `IWiaTransfer::Download` 期间，应用回调收到滤镜缓冲中的编码进度后返回 `S_FALSE` 请求取消。探针核对下载返回值、结束通知和空应用流。随后在同一 WIA 平板对象上使用新流重新下载，核对完整的 RAW 头、各行填充、17,180 字节的流末计数和最终切回 BMP。验收核对同一 USBScan 绑定和两架构客户端使用的本机滤镜摘要。此步骤测试的是 WIA 编码阶段取消。设备活动采集时的 USB 取消需单独实测。[来宾说明](../print-signing/WINDOWS-LAB.md) · [Microsoft WIA 2.0 流接口](https://learn.microsoft.com/en-us/previous-versions/windows/desktop/wia/-wia-transferring-image-data-in-wia2)

26 项相关主机回归、七个 PowerShell 绑定模型和读回的 C# 回调模型通过。主机接受完整合成导出，并拒绝错误取消结果、取消后写入、缺少取消证据及缺少 USBScan 绑定的回执。新版 ISO 读回核对 83 个文件，SHA-256 为 `fe501318a9ce79ee2ad51063d5746b7ea9ee789ca2824583440a65cb4cd31b10`。完整 Windows 的实际下载与实体扫描仍待验收。[C# 模型](../../../toolchain/windows-driver-lab/wia-cancel-client.fCQoTk/callback-model.txt) · [脚本模型](../../../toolchain/windows-driver-lab/wia-cancel-client.fCQoTk/binding-model.txt) · [主机核验结果](../../../toolchain/windows-driver-lab/wia-cancel-client.fCQoTk/retry-good-verified.txt) · [新版 ISO](../../../toolchain/windows-driver-lab/wia-cancel-client.fCQoTk/acceptance/m1136-windows-acceptance.iso)

## WIA 0.2.0.1 滤镜下载验收

验收 ISO 已纳入 0.2.0.1 的两架构滤镜和签名介质。应用探针可在原有 75 × 75 RAW BGR 单次下载中设置亮度 0、对比度 −1000，核对属性读回、每个 BGR 样本的近中灰范围及流末尾的字节计数。采集器产生像素时不使用这两个属性，滤镜负责色调。应用端要求编码阶段已有进度通知但图像字节累计为零，唯一的流结束通知累计为 17,180 字节。下载结束后切回 BMP 并复查对比度已恢复。主机可要求两种应用位数回执中的滤镜摘要均与绑定架构吻合。[来宾步骤](../print-signing/WINDOWS-LAB.md) · [WIA 滤镜回调契约](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wia_lh/nf-wia_lh-iwiatransfercallback-transfercallback)

主机 28 项回归通过。介质的 82 个文件读回一致。读回的 C# 客户端通过编译，以合成回调和图像核对成功流和五种异常。PowerShell 通过 22 项合成绑定与回滚场景。主机核对完整合成导出，拒绝缺少色调证据的旧 RAW 以及滤镜摘要不符的回执。[验收 ISO](../../../toolchain/windows-driver-lab/wia-filter-tone.EXTN4u/acceptance/m1136-windows-acceptance.iso) · [介质回执](../../../toolchain/windows-driver-lab/wia-filter-tone.EXTN4u/acceptance/media-result.json) · [C# 模型](../../../toolchain/windows-driver-lab/wia-filter-tone.EXTN4u/check-probe.txt) · [绑定模型](../../../toolchain/windows-driver-lab/wia-filter-tone.EXTN4u/binding-model.txt) · [合成导出核验](../../../toolchain/windows-driver-lab/wia-filter-tone.EXTN4u/verified-tone-model.json)

x64 WinPE 使用系统 GDI+ 处理合成的 RGB 和 BGR RAW，核对在亮度 0、对比度 −1000 时所有色样均位于 126 至 129。试验加载的滤镜 DLL 与验收 ISO 中的候选 DLL 字节一致。完整 Windows 的实际 WIA 滤镜加载、签名安装和实体扫描仍待验收。[WinPE 控制台抄录](../../../toolchain/windows-driver-lab/wia-filter-tone.EXTN4u/winpe-tone-transcription.txt)

## 从 Windows 应用验收 RAW BGR

基线为 `92aba36`。来宾脚本将已绑到候选驱动的 USB 扫描接口对应到 WIA 设备 ID，随后用 WIA 2 的原生接口打开平板。探针检查 BMP 和 RAW 格式记录及其 TYMED，写入一英寸 75 dpi 选区，再依次核对 BMP、默认 RAW RGB 和请求的 RAW BGR。通过 `IWiaTransfer` 接收一页，核对 80 字节头部和每行 DWORD 填充，切回 BMP 复查属性。导出的 `wia-scan.raw` 仍绑定到原有的驱动签名、PnP 安装及回滚回执。[客户端源码](../print-signing/WiaRawProbe.cs) · [来宾步骤](../print-signing/WINDOWS-LAB.md) · [微软 WIA 2 应用流](https://learn.microsoft.com/en-us/previous-versions/windows/desktop/wia/-wia-transferring-image-data-in-wia2)

Mac 的 21 项回归通过。ISO 读回的 C# 助手已编译，其图像检查接受一份合成流并拒绝十处头部或行填充修改。PowerShell 模型确认 RAW 请求接线、单次采集、拒绝无效路径和证据导出。20 项绑定模型涵盖 RAW 成功和缺少 RAW 回执后的回滚，既有 75×150 BMP 也通过。主机验证器独立校验 RAW 内容和回执，并拒绝同一验收同时上报 RAW 和 BMP。此轮的 COM 对象和安装回执均为模型，完整 Windows 下的实际 COM 回调与实扫仍待验证。[流模型](../../../toolchain/windows-driver-lab/wia-raw-client.I1jXZz/raw-page-model.txt) · [导出模型](../../../toolchain/windows-driver-lab/wia-raw-client.I1jXZz/raw-export-model.txt) · [绑定模型](../../../toolchain/windows-driver-lab/wia-raw-client.I1jXZz/binding-model-raw.txt) · [主机验证器](../../../tools/verify_windows_evidence.py)

通用验收 ISO 的 80 个文件读回一致，SHA-256 为 `8f310f4561d221a8e7c82116954adc7815d8154c9d59e45a7a672271b72a6203`。[ISO](../../../toolchain/windows-driver-lab/wia-raw-client.I1jXZz/guest/m1136-windows-acceptance.iso)

## 平板 RAW 格式枚举与属性联动

基线为 `29c65a6`。平板项初始化与 COM 格式枚举公布 BMP 和 RAW，默认 BMP。选择 RAW 时，属性验证接受 RAW RGB、RAW BGR 和灰度。灰度可用 1 位或 8 位。格式切换保留灰度和线稿意图，并把彩色映射到所选格式的数据类型。显式不相容的类型和位深返回参数错误。驱动更新每像素通道数、通道位深向量、DWORD 对齐的行字节数和文件扩展名。RAW 的扩展名为空字符串，项大小为零。90 和 270 度旋转按输出宽度计算行字节数，采集器使用同一行跨度公式。[属性实现](../../../driver_reimplementation/native/wia_properties.c) · [Win32 属性写入](../../../driver_reimplementation/native/wia_services_win32.c) · [微软 RAW 属性规则](https://learn.microsoft.com/en-us/windows-hardware/drivers/image/property-validation-for-raw-format-transfers) · [RAW 数据传输](https://learn.microsoft.com/en-us/windows-hardware/drivers/image/raw-format-data-transfer)

Mac 的 24 项回归通过。合成 WIA 服务覆盖 198 次属性验证调用，包含色序、两种灰度、格式回切、边界和分阶段失败。合成 COM 路径先选 BMP 再选 RAW，使用协商所得的深度和数据类型执行采集，逐字节核对 `WRAW` 流的两行像素与填充。Pi ARMv6 也通过 13 组格式及 13 组属性测试和同一 COM 采集。[COM 回归](../../../test_wia_com.c) · [Pi COM 原始输出](../../../toolchain/windows-driver-lab/wia-raw-negotiation.vP5M46/pi-com-fixture.stdout) · [Pi 属性核验](../wia-properties/pi-validation/20261129-202517-4db8c4/ssh.stdout)

Pi 同时通过 102 个采集场景、50 幅独立图像解码和 25 个项操作场景。综合运行的汇总曾沿用旧的组数和调用次数。已修正工具的汇总字段，本次以核对摘要后的 COM 原始输出和独立属性回执确认实际计数。[Pi 合并核验](../../../toolchain/windows-driver-lab/wia-raw-negotiation.vP5M46/pi-verification.json)

x86 和 x64 候选均已交叉构建及打包。与上一版的 5 个导出和 57 个导入一致，x64 展开表存在。通用验收 ISO 的 79 个文件读回一致，SHA-256 为 `405f93b448b578cc11e53fd175b90ca73f68a04055dc11adb0224e77badfd9a1`。完整 Windows WIA 服务下的应用枚举、属性写入、安装和实扫待验证。[PE 核验](../../../toolchain/windows-driver-lab/wia-raw-negotiation.vP5M46/PE-abi.txt) · [未签名候选](../../../toolchain/windows-driver-lab/wia-raw-negotiation.vP5M46/package/m1136-wia-scanner-unsigned.zip) · [验收 ISO](../../../toolchain/windows-driver-lab/wia-raw-negotiation.vP5M46/guest/m1136-windows-acceptance.iso)

## 横向和纵向分辨率不同的平板采集

基线为 `1701231`。WIA 分别校验 XRES 和 YRES，并按各自的像素密度把应用选区转换成物理边界。USB 扫描使用两者中的较高分辨率。输出时在完整的源图中选择覆盖输出像素中心的采样点，保留应用请求的宽高。源图覆盖不足时，完成已知 USB 清理并拒绝写入应用流。BMP、RAW 和传输上下文分别记录横向与纵向分辨率，旋转 90 或 270 度时交换两个轴。现有对称分辨率仍直接取原像素。[采集实现](../../../driver_reimplementation/native/wia_acquire.c) · [微软 WIA 横向分辨率](https://learn.microsoft.com/en-us/windows-hardware/drivers/image/wia-ips-xres) · [RAW 数据头](https://learn.microsoft.com/en-us/windows-hardware/drivers/image/wia-raw-data-header) · [旋转与图像头](https://learn.microsoft.com/en-us/windows-hardware/drivers/image/wia-ips-rotation)

新增实链合成回归在旧代码上复现了两种非对称请求被拒绝。修订后，75×150 dpi BMP、300×200 dpi 彩色 RAW 旋转以及源行覆盖不足用例通过优化和 ASan/UBSan 测试。数学枚举对 49 种 DPI 组合核对 741,958 个横纵轴起点或终点。Mac 通过 22 项回归。Pi ARMv6 通过 102 个采集场景，独立解码了 50 幅 BMP 或 RAW，另通过 25 个项操作场景。[端点检查](../../../toolchain/windows-driver-lab/wia-dual-dpi.6S53Td/geometry-proof.json) · [Pi 回执](../../../toolchain/windows-driver-lab/wia-dual-dpi.6S53Td/pi-native/20261129-200334-21a9be/ssh.stdout)

Windows x86/x64 候选已交叉构建。相对上一版，各有 5 个原 COM 导出和 57 个导入，x64 展开表存在。首次链接因 Homebrew 的 LLVM 动态库搜索路径不匹配而退出，改用独立的链接进程库路径后通过。未改变公共工具链接。未签名候选 ZIP 的 SHA-256 为 `53a5442aa7dbf88741f2c033462817053666df89cb8d44a6527d5e4ee07943b5`。[PE 核验](../../../toolchain/windows-driver-lab/wia-dual-dpi.6S53Td/PE-abi.txt) · [未签名候选](../../../toolchain/windows-driver-lab/wia-dual-dpi.6S53Td/package/m1136-wia-scanner-unsigned.zip)

通用验收 ISO 增加 `-CaptureAsymmetricDpi`，由 Windows 客户端请求一英寸的 75×150 dpi 彩色选区。Mac PowerShell 从 ISO 读回脚本，验证了六项属性传递、输出尺寸不符时拒绝保存，以及 18 项绑定和回滚模型。主机验证器核对合成 BMP 的 75×150 像素和两轴密度。新版 ISO 的 79 个文件读回一致，SHA-256 为 `0f32581b1bc3137d8d22b61755aa47a2fa571a500ca512f38a4704fff3f687b5`。完整 Windows 上的安装、WIA 属性联动和实际扫描仍待验收。[来宾说明](../print-signing/WINDOWS-LAB.md) · [应用模型](../../../toolchain/windows-driver-lab/wia-dual-dpi.6S53Td/axis-client-model.txt) · [绑定模型](../../../toolchain/windows-driver-lab/wia-dual-dpi.6S53Td/binding-model.txt) · [验收 ISO](../../../toolchain/windows-driver-lab/wia-dual-dpi.6S53Td/guest/m1136-windows-acceptance.iso)

2026-11-26。**完整驱动未完成，S07 保持开放。** 本轮将 `drvAcquireItemData` 的受限平板下载路径接到独立采集核心、传输回调及 IStream；此前该 COM 方法全部为 E_NOTIMPL。新路径已编译进 x86/x64 模块，并通过本机/Pi 的合成系统 API 验证；没有执行 Windows PE、打开真实 Windows 端口或进行真实图像扫描。

新增 [wia_acquire.h](../../../driver_reimplementation/native/wia_acquire.h)、[wia_acquire.c](../../../driver_reimplementation/native/wia_acquire.c)、[wia_acquire_win32.h](../../../driver_reimplementation/native/wia_acquire_win32.h) 和 [wia_acquire_win32.c](../../../driver_reimplementation/native/wia_acquire_win32.c)，接到 [COM provider](../../../driver_reimplementation/native/wia_com_win32.c)。[硬件状态](../../../driver_reimplementation/native/wia_hardware.h)增加采集借用标记，最终硬件关闭拒绝仍在采集的句柄。原有采集/USBSCAN 引擎、属性、树、格式和能力核心未修改。

## 原始接口依据

[original-contract.json](original-contract.json)与 [提取脚本](extract_original.py)保存两个原始 DLL 的摘要、四个函数区间、九处选定指令、回调 IID 与九个属性 ID。[x86 采集入口](x86-6cc0-acquire.asm)、[回调查询](x86-aa00-query-transfer-callback.asm)、[原始流采集](x86-5bb0-stream-acquire.asm)和 [x64 入口](x64-83b0-acquire.asm)只作静态分析，没有执行原厂二进制。

| 契约 | 原始依据与当前实现 |
|---|---|
| 回调查询 | IID `a9d2ee89-2ce5-4ff0-8adb-c961d1d774ca`；MINIDRV_TRANSFER_CONTEXT callback 偏移 x86 `0x58`、x64 `0x68` |
| 虚表 | GetNextStream 第 3 槽，SendMessage 第 4 槽，IStream Write 第 4 槽 |
| 参数快照 | ReadMultiple 九项：XRES/YRES、XPOS/YPOS、XEXTENT/YEXTENT、DATATYPE、BRIGHTNESS、CONTRAST |
| 设备错误输出 | 参数/类别/回调 QI 失败保持原输出；成功 QI 后清零，与原入口指令一致 |
| 标志 | 下载 bit2；本轮未实现 upload/file-storage 和其他 acquisition 类别 |
| 数据输出 | GetNextStream 取得应用流，STATUS 消息携带百分比与实际已写字节，调用结束前释放本方引用 |

布局/原型与微软 [MINIDRV_TRANSFER_CONTEXT 及接口头文件](https://raw.githubusercontent.com/microsoft/win32metadata/main/generation/WinSDK/RecompiledIdlHeaders/um/wiamindr_lh.h)、[WiaTransferParams](https://learn.microsoft.com/en-us/previous-versions/windows/desktop/wia/-wia-wiatransferparams)及 [流传输常量](https://learn.microsoft.com/en-us/windows-hardware/drivers/image/wia-transfer-constants)核对。驱动只发 STATUS；END_OF_STREAM/END_OF_TRANSFER 由 WIA 服务生成，未手工重复发送。没有复制微软示例实现，也没有使用已安装 SDK/WDK 头文件编译。

## 当前采集路径

成功 STI 初始化后，WIA 读取属性和项名/完整名、查询回调并取得 IStream，然后借用现有 file 与第一个专用 event，调用 [已有端口采集核心](../scan-port/REPORT.md)。不会再次发现或独占打开同一设备。GET→LOCK→SET→START→设置/事件/图像→RELEASE 及 Gray/BRG 行重组均由已有独立 C 引擎执行。

当前仅 Flatbed、BMP、TYMED_FILE、DATATYPE 0/2/3（黑白 1 位/灰度 8 位/彩色 24 位）、相同 X/Y 的 75/100/150/200/300/600/1200dpi、rotation 0、brightness/contrast 0。候选分辨率不证明设备能力；大页/高 DPI 仍受整页缓冲区和原引擎预算限制，不能宣称每档都支持满幅。

WIA 像素区域转换为覆盖它的百分之一英寸硬件矩形：left/top 向下取整，right/bottom 向上取整。随后只从已采集到的像素中裁取请求区域；实际数据覆盖不足就失败，不插值、填白或补行。这是新的独立取整/裁剪策略，真实设备坐标原点与边缘仍需实机验证。本轮独立解码中的 crop 场景验证水平裁剪，不扩大为全部区域策略的实测证明。

BMP 使用底朝上的四字节对齐行：1 位 MSB-first、黑白两项 palette；8 位 256 项强度 palette；24 位 RGB→BGR。黑白按 WIA Threshold 0..255 比较，不能据此认定已复刻原 SDK 的全部阈值/渲染曲线。实际像素和 padding 均显式写出，不依赖 GDI+；当前 GDI+/其他 codec/SDK 图像行为继续开放。

采集完整页面后才编码并顺序写入应用流，尺寸和 header 已知，不需要原包的线程式边采边传、seek/补头路径。输出从应用所供流的当前位置开始，不创建隐藏文件或自动 seek/truncate。传输 context 更新为输出尺寸、位深和 BMP 大小；矛盾的 DEPTH 先通过服务写回。清理九项 PROPVARIANT、BSTR 与本方 COM 引用。

## 错误、取消和明确差异

回调 S_FALSE 请求协议取消；负 HRESULT 在结算后原样传播。流写入失败传播 HRESULT；成功返回但计数不足报 STG_E_WRITEFAULT，不重试已写数据，不回滚或重新生成应用流。采集阶段 STATUS 的已传输字节为零，输出阶段只计实际完整写入的字节。

I/O、设备 ownership 或 capture cleanup 未知时，仍释放已知的 BSTR、应用流和回调引用，保留设备借用、工作区和待完成 I/O 缓冲区。采集与硬件都被阻断，COM 处置隔离实例、禁止卸载，不自动重试/恢复。若失败接口输出带有不明所有权指针，则保留该指针；PropVariantClear/堆释放失败也保留未确认状态。调用必须串行、不可递归进入；这里只验证引用计数并发，未证明完整 COM/apartment 或服务并发行为。

新实现加入参数/类型/容量检查、显式未初始化拒绝和已知资源清理，替代原包的若干未检查输出、泄漏/补白/阻塞等待路径；新的内存分配图、整页缓存、状态通知时序、取整和流写入方式均不同，不宣称逐调用或原 allocator 的差分等价。原入口多余的两次标量读取未保留。新代码直接传播 GetNextStream 失败，不把异常一概改为成功或重试。

RAW、Feeder/Film、多页、文件/文件夹 upload/download、非零亮度/对比度/旋转、非对称分辨率、WIA1 与完整取消/断连恢复继续未实现，不以本轮关闭全范围要求。属性写入、删除及未移植方法仍为 E_NOTIMPL。

## 验证与交付

[最终本机记录](validation-20261126-172238/result.json)为四项检查通过：COM 和完整 native stream 链路各有优化/ASan+UBSan 构建。[49 场景 fixture](../../../test_wia_acquire.c)实际链接 WQ→CP→SW→AC，只替换系统 API，覆盖黑白/灰度/彩色、深度修正、裁剪、参数/类别/模式拒绝、VARIANT/服务失败、回调/stream 失败与短写、取消、永久 pending、缺行、六处分配和六处释放失败、脏失败输出等。

[Python 独立解码](../../../test_wia_acquire.py)检查 gray/color/mono/crop/depth 五份合成 BMP 的 header、palette、padding、方向和像素。COM suite 的正向 acquisition 使用 capture 替身，另有 unknown capture→provider 阻断/隔离检查；不将它冒充同一 COM 调用已跑真实设备。独立 stream fixture 则调用真实采集/USB 代码的系统替身链路。

既有各 12 组硬件、item-properties、树/9 字符串故障、能力/25 分配与 25 释放故障、格式、属性/180 次辅助请求和 COM/33 路由/4,000 次引用循环均通过。另验证硬件采集借用未释放时拒绝关闭。旧代码首轮可运行后，复核收紧了未知 I/O 下已知应用引用的释放；早期记录和构建保留，最终版本另行完整验证。

[Pi 最终输出](pi-validation/20261126-172239-224b75/ssh.stdout)记录 ARMv6/32 位下 COM suite、49 stream 场景和五份独立 BMP 解码通过，所有编译/执行 wait0；[SSH 收据](pi-validation/20261126-172239-224b75/ssh-result.json)为 wait0、212.05 秒。只在 uid1000 普通目录构建/替身运行，无 root、实际 USB、服务修改、注册、安装或真实图像采集。

[x86](windows-x86-current/static-verification.json)、[x64](windows-x64-current/static-verification.json)、[55 项布局断言/架构](abi-layout-probe-final/result.json)通过，包括 transfer context 120/144 字节、回调偏移 88/104、24 字节 WiaTransferParams、回调与流槽和借用传输布局。DLL 五个原名/序号导出不变；导入 WIASERVC 23、OLEAUT32 3、KERNEL32 19、USER32 2、ADVAPI32 3、SHLWAPI 1、OLE32 1、SETUPAPI 4 项，无 CRT/厂商 DLL、TLS、延迟导入或可写可执行节。英文资源表仍与原包字节一致。

| 文件 | 字节 | SHA256 |
|---|---:|---|
| x86 / m1136_wia2_com_partial.dll | 61440 | `810ffd42c53c543a86e954453cff882adaf5d4a3ffae5b93f176956383ddfcdf` |
| x86 / test-wia-com.exe | 5120 | `5af5a48d96f0484ecab5a89f79037a64567e30755d9eb5bd43795df9acc8d44b` |
| x64 / m1136_wia2_com_partial.dll | 67584 | `24fe4d21a5750c31963aed7e3c9eddf30337b52b4f32bdd80c51b6e94dec320f` |
| x64 / test-wia-com.exe | 5632 | `2639d1d80cee5c8a81b79f33060b5fac50e78a250beb60d5bc3e40fd8587ff05` |

[m1136-wia-acquire-partial.zip](m1136-wia-acquire-partial.zip) 为 208,475 字节，SHA256 `dea8b6c66b3252aa4883383bd1ea2583ea33a80e2dbb406e17783e17a16a0401`，71 文件、52 个 source 文件。含 GPL-2.0-or-later 对应源码、fixtures、构建工具、GPL 全文和 [构建/生命周期说明](package/BUILD.md)，不含原厂可执行代码或二进制。

[独立仅源码验证](independent-source-validation/result.json)从 ZIP 的 source 重建四个 PE，均逐字节一致，包内四项检查也通过；构建不需要原厂材料。Windows 客户端只把 NULL acquisition 的预期改为参数错误，不提供真实服务上下文，也未执行。[最终核验](final-check.json)检查当前摘要、原始属性 ID/回调 IID/指令、资源、布局、源码包和报告链接。

完整 Windows 运行/服务/安装、真实独立图像、剩余采集模式/图像算法与 UI/SDK、全包 x86/x64 和打印/异常恢复范围继续开放。真实图像仍待非敏感/空白原稿状态；本轮不关闭完整驱动目标。

## 75 和 150 dpi 的 WIA 选区边缘

基线为 `666b41f`。WIA 应用以像素指定选区，设备请求使用百分之一英寸。原来分别对起点和终点取整，起点仍可能落在像素之间。例如，75 dpi 下请求从像素 2 开始的一行时，旧请求的纵向范围为设备单位 2 到 4。设备若向下取整跨度，返回 1 行，按原点换算后的本地裁切却需要 2 行。

采集起点现在向下对齐至同时是整像素的设备坐标，75 dpi 每 4 个设备单位对齐一次，150 dpi 每 2 个单位对齐一次。终点仍向上取整，返回图像仍按应用原始选区裁切。合成传输返回覆盖不足时，端口释放后仍报告失败，应用流不写入图像。数学枚举验证这两个分辨率在允许的横纵范围内共 2,938,160 个整数像素区间在跨度向下取整时仍被覆盖。[覆盖计算结果](../../../toolchain/windows-driver-lab/wia-roi-grid.gZKpOc/geometry-proof.txt)

新回归在修改前复现了实际 SET 坐标断言失败。修改后，优化和 ASan/UBSan 构建均通过设备坐标、75 dpi BMP 输出像素、150 dpi RAW 输出像素及覆盖不足时无输出的检查。WIA 采集、COM、安装元数据共 10 项 Python 测试通过。两架构 DLL 已重新构建并打包，通用 ISO 的 79 个文件读回一致，两份 DLL 与编译产物逐字节一致。16 项绑定模型已用该介质复测。真实设备的取整、完整 Windows 安装及实际采集仍待验收。[新版候选 ZIP](../../../toolchain/windows-driver-lab/wia-roi-grid.gZKpOc/package/m1136-wia-scanner-unsigned.zip) · [验收介质清单](../../../toolchain/windows-driver-lab/wia-roi-grid.gZKpOc/guest/media-result.json) · [绑定模型](../../../toolchain/windows-driver-lab/wia-roi-grid.gZKpOc/binding-model.txt)
