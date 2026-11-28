# M1136 / M1130–M1210 家族：功能与模块地图

更新：第一轮 71 组批处理已经结束，见 [RESULTS.md](RESULTS.md)。下表中的排队描述保留初始盘点语境，实际自动处理状态以完成报告为准。后续人工协议复核见 [状态与耗材](../focused/STATUS-PROTOCOL.md)、[扫描通信](../focused/SCAN-PROTOCOL.md)；自动导出完成不等于功能验证完成。

## 长期目标与当前恢复状态（2026-11-04）

用户明确要求复刻整个Windows驱动包的内容，不以Linux基本打印/扫描可用作为最终完成标准。范围包括打印管线、UI及资源、状态/设置、TWAIN/WIA、USB/EWS、安装/卸载、家族共享模块和第三方库对接；各项分别记录静态理解、独立实现与兼容性验证。其他机型代码仍纳入软件分析，但不能把对应硬件能力算到M1136上。

第一轮3个失败函数已全部补充导出，合计80,224个函数有C伪代码；[定向恢复报告](recovery-20261104/REPORT.md)保留修复方法、失败实验、已知语义限制和原件哈希检查。没有把未取得的新版套件或可选第三方DLL算作已覆盖。

## 独立实现进度

已有支持逻辑、扫描字节层、限定Gray8/RGB24行重组、[单页事务模型](../reimplementation/scan-session/REPORT.md)及 [抽象传输](../reimplementation/scan-transport/REPORT.md)；已有 [受限同步桥接](../reimplementation/scan-bridge/REPORT.md)，[可选主机完成确认](../reimplementation/scan-completion/REPORT.md)已有511项Python回归。[C资源树与线程/缓冲区验证](../reimplementation/native-owner/REPORT.md)已有22个原生场景。2026-11-07进一步接通 [Python→ctypes→C内存后端](../reimplementation/native-adapter/REPORT.md)：39项新Python集成测试、全套550项通过，15个C ABI场景通过检查器。同日新增[USB完成契约与包边界](../reimplementation/usb-contract/REPORT.md)：9组libusb源码核验、20个C异步场景及29项新Python测试，该阶段总数579；新C按真实公开头文件编译，函数表是测试替身。现进一步通过[固定宽度模拟ABI/ctypes接到包暂存层](../reimplementation/usb-sim-adapter/REPORT.md)：该阶段新增37项Python集成测试及10个C ABI场景，总数616。随后[接通现有通道/ScanBridge身份票据及行重组](../reimplementation/usb-bridge/REPORT.md)：该阶段新增47项、总数663，覆盖合成单页、分段写、两类取消、迟到ACK及真实SIGINT收尾。随后[usbmon选择性记录/离线配对核心](../reimplementation/usbmon-offline/REPORT.md)新增56项，该阶段719项通过。最新[私有文件与采集边界](../reimplementation/capture-io/REPORT.md)再新增57项，该阶段776项通过；已真实测试本机0700/0600日志、短写/失败和子进程退出，合成ring接到原选择核心，尚无真实Linux读取/身份监测器。文件一致性、fsync和本地批次确认不等于捕获完整、断电耐久或内核flush。此前[注入式读取协调](../reimplementation/usbmon-reader/REPORT.md)新增44项，全套820项通过，明确MFETCH不合并flush、选择性read_span及MFLUSH数量/未知结果；旧writer checkpoint增加两次目录fsync，唯一修订有基线/哈希。此前[匿名映射生命周期](../reimplementation/mapped-owner/REPORT.md)新增24原生场景和8个Python集成方法，全套828项通过；真实fork/mprotect/本地IPC/waitpid仅验证自有writer与已登记借用者，不证明内核usbmon/USB完成，也未接回读取器。此前[独立进程合成provider](../reimplementation/process-provider/REPORT.md)新增31项、全套859项通过；worker单独持有匿名映射，经有界IPC接回读取协调/私有文件。VMA文件引用与延迟fput已按源码核对，helper退出不当内核注销证明。最新[进程中断边界修正](../reimplementation/process-boundary/REPORT.md)新增8项、当前867项通过：未知read/追加不得再读，close标记不得冒充关闭完成，readiness返回后重新检查期限。原版5个断言失败及唯一旧代理源码修订均保留。仍无安全生产launcher、实际Linux provider或ARM32运行验证。参考Linux v6.1错误事件的丢失计数有盲点，已明确零dropped不等于捕获完整。旧包装层两处保留表移除的明确修订保存基线/哈希；C和既有通道/桥接未改。未连接libusb传输实现，真实父资源生命周期、claim/close恢复和硬件验证仍待完成。512字节物理包与32字节逻辑头分层，已缓冲数据阻止下一OUT；Darwin取消的clear-halt副作用已单列。资源及字节仍为合成，没有真实USB；检查器未覆盖真实libusb或整个CPython/FFI，不证明异步USB全部使用者已结束；没有生产级服务协调、defaults/reset或自动重试，不能视为完整原生生命周期复刻。2026-11-04补出的首轮未识别入口0x10001000仍单列于 [字节层报告](../reimplementation/scan-core-20261104/REPORT.md)。这些还不是Windows ABI替代驱动，SDK算法和完整打印/扫描核心仍未完成。逐项状态见 [复刻验收矩阵](REIMPLEMENTATION-MATRIX.md)，代码见 [新核心说明](../../driver_reimplementation/README.md)。

## 如何理解“全量反编译”

本轮全量指：**对已取得的 2012 年驱动 CAB 中的所有 PE 文件盘点，并对 71 个不同代码组逐一尝试自动反编译**。它不等于所有 Windows HP 套件版本，也不包含设备内部固件源码。

285 个 PE 路径中，279 个整文件哈希不同。大量本地化文件具有相同代码和不同语言资源；通过文件名、架构、ImageBase、导入表和可执行节字节分组后得到 71 组。每组保留原文件映射，选择一个代表文件做代码分析。完整原包仍在 extracted/ 中。

自动反编译产物是 C 风格伪代码，不是原始工程：类型、结构体、调用约定、变量名、类关系和分支条件可能恢复错误。**即使工具没有报错，也不代表恢复正确。** 例如最初的 HPM1210LM 输出中，1000abd0 附近出现不合理的栈变量/空指针分支，需要对照已保存的反汇编修正；不能把原始伪代码直接拿来实现写入协议。

## 功能定位

此前[打印封装阶段](../reimplementation/print-wire/REPORT.md)新增ZJS数值块/单色页/已有JBIG数据封装及显式二值位打包，28项新增、当时全套895项通过；公开HPLIP函数909组字节对照一致。此前[JBIG阶段](../reimplementation/jbig-core/REPORT.md)新增受限单平面QM压缩与紧凑栅格连接，18项新增、当时913项通过；332组有效图像及4992×7016合成栅格编码/回解通过，GPL公开算法移植关系已注明。此前[两行TP与作业阶段](../reimplementation/print-job/REPORT.md)核对SD默认L0=128/order=3/options=0x5c，新增两行TP与限定完整多页PJL/ZJS；25项新增、938项通过。最新[Gray8渲染阶段](../reimplementation/print-render/REPORT.md)增加阈值/Bayer4与显式旋转/镜像/放置，23项新增、961项通过；328组与另写C模型相同，整页灰度流水线通过。派生ZjbigEncoder的MX=16覆盖已按指令核对，当前固定模板仍缺ATMOVE；新量化不当原厂FED等价。SD的JBIG_Start/Write/End实际导入自已取得GC，不是依据错误字符串猜测缺少ZJBIG.dll；GC算术收尾指令进一步核对。最终设备配置/ATMOVE、原厂渲染契约及完整参数、真实USB输出和独立实机打印仍未验证；完整限定字节作业不等于物理接受。

| 功能范围 | 主要模块或证据 | 当前可信程度 / 下一步 |
|---|---|---|
| 电源管理：休眠、自动关机 | HPM1210SU.DLL 的 EcoSMART XML；HPM1210LM.dll 的 1000abd0、1000ad60 | UI、构造指令与解析已人工追踪；15/0 查询已实机验证；Linux 写入和保存行为未验证 |
| 打印语言监视与回传 | HPM1210LM.dll：InitializePrintMonitor / InitializeMonitorEx、PJL 字符串 | 已生成首份完整自动伪代码导出；其他状态命令逐项待审 |
| Windows 打印处理器 | HPM1210PP.dll：OpenPrintProcessor、PrintDocumentOnPrintProcessor 等 | 导出表已定位，自动反编译排队；不是可以直接替代 CUPS 的模块 |
| 页面渲染/打印数据生成 | HPM1210SD.DLL：DrvEnableDriver、DDMPageMark、ZjsPrintStream 等 | 已核对writeChunk机器码和SD→GC的JBIG导入；已有Gray8阈值/Bayer4/几何、限定多页作业与三行/两行TP编码；新渲染有自写C模型对照，原厂渲染及最终配置仍待核验 |
| 图形共享组件及JBIG编码入口 | HPM1210GC.dll：图形导出及JBIG_StartEx/Start/Write/End | 已静态定位压缩入口并核对QM收尾部分指令；新增单平面公开算法移植不等于完整GC/回调ABI，不能因此声称M1136支持彩色打印 |
| 纸张、份数、分页、缩放、纸型、打印快捷设置 | HPM1210SU.DLL 的 MONO_PAPER_TAB、MONO_FINISHING_TAB、MONO_EFFECTS_TAB、MONO_QUICKSETS 等 XML | UI 定义已提取；软件处理和设备命令需分别追踪 |
| 自定义纸张、水印、预览 | MONO_CUSTOM_PAPER_DIALOG、MONO_WATERMARK_DIALOG、MONO_PREVIEW；相关 AP/AF 导出 | UI/处理入口已定位；不等于打印机固件具备对应指令 |
| 清洁页、服务页、页数、服务 ID | MONO_CLEANING_PAGE_DIALOG、MONO_SERVICES_TAB；APSubmitCleaningJob、EPConfigPageCountInit 等 | 有确切 UI 和函数入口；未调用，未执行清洁或出纸 |
| QuietMode、DuplexImageAdjust | 语言监视器设置模板及共享家族代码 | 字符串/代码存在；型号条件与硬件支持未确认，不能直接用于 M1136 |
| Windows 状态窗口与本地化 | HPM1210SM.exe、HPM1210SMs.dll | 模块/资源已定位，覆盖多个语言变体 |
| TWAIN 平板扫描 | M1130.ds：DS_Entry；USB/图像库依赖 | 已找到实际扫描驱动；TWAIN 消息分派、参数和图像传输需人工跟进 |
| WIA 扫描与图像过滤 | m1130wia.dll、m1130wia2.dll、HPImgFlt.dll | COM/WIA 入口已定位；WIA 版本差异及设备协议待分析 |
| USB/EWS 底层 | mvusbews.dll：OpenBulk、ReadBulk、WriteBulk 等；mvusbews.sys | 函数接口已定位；内核 IOCTL/端点/帧格式待反编译审查 |
| EWS 高层管理 | mvhlewsi.dll：GetPrinterInformation、GetConsumableInformation、GetPage 等 | M1136 USB EWS耗材GET已实机成功；独立HTTP/XML解析可用，其他端点不能据此算已验证 |
| 网络、Wi-Fi、WPS | mvhlewsi.dll 中的 StartWifiScan、RunWPS 等 | 是家族共享代码，**不能让 USB-only M1136 获得无线硬件功能** |
| 传真 | HPM1210FAX.sys、HPM1210FPSD/FPSU | 属其他 M1210 家族机型；M1136 无传真硬件，不是遗漏的可解锁功能 |
| 图像编解码、显示、效果、TWAIN 封装 | LEADTOOLS组件，见模块清单 | LoadLibraries/GetLoadedLibraries已有独立离线控制核心；1603个绑定不是1603个算法实现，图像核心仍待复刻 |
| Windows 驱动框架安装 | WdfCoInstaller01009.dll（x86/x64） | x86版本/命名/路径逻辑已有独立离线核心；不包含安装/卸载、注册表、服务及Windows ABI验证 |

## 产物位置

均相对于本目录：

- `MODULES.md`：人工可读模块清单。
- `inventory.json`：285 个 PE 路径的哈希、版本、导入和导出表。
- `modules.json`：71 个代码组及代表文件、本地化变体映射。
- `modules/<代码组>/strings.tsv`：ASCII / UTF-16LE 可打印字符串及原始文件偏移。
- `modules/<代码组>/resources/`：代表 PE 文件的所有资源；其余语言资源仍保留在原包。
- `decompiled/<代码组>/pseudocode.c`：自动 C 风格伪代码。
- `decompiled/<代码组>/functions.tsv`：每个已识别函数、地址、大小、导出状态。
- `decompiled/<代码组>/calls.tsv`：静态识别的函数调用边；动态/虚调用可能缺失。
- `decompiled/<代码组>/protocol-string-xrefs.tsv`：相关字符串的已识别交叉引用。
- `decompiled/<代码组>/summary.json`：函数数量、失败、预算跳过、跳转包装统计。
- `ghidra-projects/`：可继续人工审查的 Ghidra 工程。
- `recovery-20261104/`：3个失败函数的补充导出、原工程副本、重复验证与加载表索引；原工程不写回。
- `logs/`：每个模块的详细分析日志。
- `PROGRESS.md` / `progress.json`：实时批处理进度，后者为机器可读。

## 批处理约束和复跑

- 使用官方 Ghidra 12.2，下载 SHA-256 已与 GitHub Release 的 digest 一致核对。
- Mac ARM64 的反编译器从包内源码本机编译；只运行分析工具，**没有执行任何被分析的 Windows 程序**。
- 单模块串行处理，Ghidra 分析最多 2 个工作 CPU，Java 最大堆 2 GiB（不是整个进程内存的硬上限）。
- 分析每模块最多 120 秒；生成伪代码每函数最多 5 秒、每模块 240 秒；进程总墙钟上限 450 秒。超时和失败都留下记录。
- `exported` 仅表示工具已完成导出，没有记录到函数失败/预算跳过；不代表找到了二进制的每一段代码，更不代表功能验证完成。
- `partial` 的具体缺口查看函数表与日志；`failed` 表示该组没有成功完成导出。
- 复跑：在研究根目录运行 `.venv/bin/python tools/run_decompile_batch.py`，已有 summary 的导出将复用。部分失败的组要先另存旧输出再单独重跑，不能盲目删除证据。
- 停止：向 `batch.pid` 中的批处理 PID 发送 SIGTERM；调度器会转发给当前分析进程并保存状态。不要使用 kill -9，除非正常停止失效。

**本轮没有连接树莓派或打印机，没有增加保活查询，不影响超过 5 小时闲置测试。** 后续协议测试，特别是清洁、复位、写入、维护和固件功能，必须另行确认，不能批量发送本目录搜到的指令。

## 合理的后续交付

按[GOAL.md](../../GOAL.md)以可运行功能为中心推进；早期“最后考虑压缩”的排序已不适用：

1. 在Gray8渲染/有效JBIG/完整限定作业基础上补足MX=16/ATMOVE等编码配置、核对原厂渲染差异，并推进真实输入、完整参数及独立打印后端；
2. 将已有扫描核心接到真实且有界的传输，补足限定模式端到端功能；
3. 工具准备好后，另行授权Pi预检与具体独立作业，不把既有HPLIP成功当成新核心验收；
4. Windows ABI/SDK/扫描接口/UI/安装逐项实现与实测，Pi成功不能替代；
5. 保留管理查询证据及当前15/0电源配置，无需为了开发反复写入设备。

不能把自动输出打包就称为“完整可编译驱动”。若最终发布独立实现，应明确分离原厂二进制/反编译材料与独立代码，并核对适用许可。
