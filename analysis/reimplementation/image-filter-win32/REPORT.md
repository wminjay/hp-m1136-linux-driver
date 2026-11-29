# HPImgFlt默认Windows接线、RAW与原名导出

## WIA 预览取消与下一次传输

预览应用在 `GetNextStream` 返回 `S_FALSE` 或 `WIA_STATUS_SKIP_ITEM` 时，BMP 和 RAW 滤镜保留原状态码并结束本次处理。未完成的下载收到结束通知时释放缓存，不向应用补写图像。结束通知也清除上一次下载的取消状态，让同一个滤镜对象接受下一次传输。[WIA 回调实现](../../../driver_reimplementation/native/image_filter_com.c) · [预览流实现](../../../driver_reimplementation/native/image_filter_raw.c) · [WIA 传输结束通知](https://learn.microsoft.com/en-us/windows-hardware/drivers/image/wia-transfer-constants) · [WIA 取消和跳过状态](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wiamindr_lh/nf-wiamindr_lh-iwiaminidrvtransfercallback-getnextstream)

旧代码复现五个新增失败。修订后主机的优化及 sanitizer 验证通过，相关 Python 测试共 22 项。候选升级至 `0.2.0.2`，重建两架构滤镜，微型驱动仍为原已验明的构建。WIA 签名 ISO 读回 30 个文件，合并验收 ISO 读回 83 个文件，合并 ISO SHA-256 为 `6af5c048f1cb2091f6f65bff489827caa8cc75e862c90bdde5401abba13c18ed`。完整 Windows 的实际预览和下载回调、签名与安装待验收。[旧版失败记录](../../../toolchain/windows-driver-lab/wia-filter-cancel.Ql3YE2/baseline-regression.txt) · [未签名候选包](../../../toolchain/windows-driver-lab/wia-filter-cancel.Ql3YE2/package/m1136-wia-scanner-unsigned.zip) · [新版验收 ISO](../../../toolchain/windows-driver-lab/wia-filter-cancel.Ql3YE2/acceptance/m1136-windows-acceptance.iso)

Pi ARMv6 32 位通过 64 个 COM 场景和 75 个默认适配场景。首轮默认适配测试在 45 秒编译时限到期，使用相同 C 源码、把编译时限增至 240 秒后，两个测试在 114 秒内通过。另有 17 项主机 COM 和回执核验测试通过。[Pi 首轮](../../../toolchain/windows-driver-lab/wia-filter-cancel.Ql3YE2/pi-tests.txt) · [Pi 重跑](../../../toolchain/windows-driver-lab/wia-filter-cancel.Ql3YE2/pi-tests-retry.txt)

## 独立扫描器的 BMP 滤镜

基线为 `3f8e0cb`。独立 COM 类将采集器输出的 BGR24、Gray8 和一位线稿 BMP 送入同一 GDI+ 处理链，再按输入位深、行序和两轴像素密度写回。灰度支持正序和反序调色板。一位线稿以 128 为阈值转回黑白，行填充和末字节的闲置位归零。普通下载使用采集器已经应用的旋转，预览旋转 90 或 270 度后交换两轴密度。BMP 写入从应用流末尾开始，处理前检查输入长度、像素偏移、调色板及最终输出预算。[格式头](../../../driver_reimplementation/native/image_filter_raw_header.c) · [流处理](../../../driver_reimplementation/native/image_filter_raw.c) · [WIA 回调](../../../driver_reimplementation/native/image_filter_com.c)

主机 15 项回归通过。现有采集器生成的 28 份 BMP 经独立像素解码，滤镜解析后按原尺寸重建的 54 字节 BMP 头逐字节一致，覆盖不同位深、四向旋转、裁剪和非对称分辨率。合成 COM 样本另外核对了 BMP 末尾追加、预览交换密度和无效调色板的拒绝。[采集器对照](../../../toolchain/windows-driver-lab/wia-filter-bmp.q4C0HX/acquisition-contract.json)

Pi ARMv6 通过 73 个默认适配场景、61 个既有 COM 场景和 14,404 项原厂头检查。回执中的源码摘要与当前文件一致。[Pi 回执](pi-validation/20261129-210927-b48818/ssh.stdout)

x86 和 x64 WinPE 均加载 DLL 并核对两个 COM 类工厂。探针将同版实现链接到测试程序，使用系统 GDI+ 核对 8 位灰度亮度及调色板、九像素一位线稿反序调色板及填充、24 位 BGR 像素及两轴密度。原 RAW 场景也全部通过，两次探针退出码为零。ISO 的五个文件通过读回比对，测试来宾均已关闭，原介质和配置的摘要复核通过。[x86 控制台抄录](../../../toolchain/windows-driver-lab/wia-filter-bmp.q4C0HX/x86-console-transcription.txt) · [x64 控制台抄录](../../../toolchain/windows-driver-lab/wia-filter-bmp.q4C0HX/x64-console-transcription.txt) · [介质摘要](../../../toolchain/windows-driver-lab/wia-filter-bmp.q4C0HX/media.sha256) · [恢复记录](../../../toolchain/windows-driver-lab/wia-filter-bmp.q4C0HX/restored-vm-files.txt)

独立 CLSID 已写入 0.2.0.1 候选 INF 并通过原生 InfVerif，完整 Windows 中的 WIA 扩展加载和实体 USB 扫描待验收。微软的 INF 接线通过 WIA 的 UI 类 ID 关联滤镜，WIA 预览和下载均使用该扩展。[微软滤镜注册](https://learn.microsoft.com/en-us/windows-hardware/drivers/image/installing-an-image-processing-filter) · [微软滤镜加载](https://learn.microsoft.com/en-us/windows-hardware/drivers/image/introduction-to-image-processing-filters)

## 独立扫描器的灰度和线稿 RAW 流

基线为 `6a5c4d7`。独立 COM 类接受 8 位灰度和 1 位线稿 RAW，两种黑白极性均受支持。滤镜按原始行序将灰度样本展开到 24 位 BMP，再交给 GDI+ 处理。输出恢复输入的通道位深和极性，并保留 DPI、行序与 DWORD 对齐。线稿按最高有效位优先打包，处理后的灰度以 128 为阈值转回黑白，末字节的闲置位和行填充归零。暂存 BMP 和应用 RAW 分别计算大小，应用的字节预算照常约束最终写入。[RAW 流处理](../../../driver_reimplementation/native/image_filter_raw.c) · [WIA RAW 格式头](https://learn.microsoft.com/en-us/windows-hardware/drivers/image/wia-raw-data-header) · [WIA 黑白极性](https://learn.microsoft.com/en-us/windows-hardware/drivers/image/wia-ips-photometric-interp)

主机 15 项回归通过。现有采集器生成的 11 份灰度和线稿 RAW 各自通过独立像素解码与滤镜格式头校验，覆盖四向旋转、裁剪、单像素选区和九像素跨字节行。Pi ARMv6 通过 67 个默认适配场景、61 个既有 COM 场景和 14,404 项原厂头检查。新增场景核对两种灰度极性及行序、线稿预览旋转和无效位深或极性。[采集器接口对照](../../../toolchain/windows-driver-lab/wia-filter-gray.2dG5y5/acquisition-contract.json) · [Pi 回执](pi-validation/20261129-210126-532813/ssh.stdout)

x86 和 x64 WinPE 均加载 DLL 并检查两个 COM 类工厂。探针将同一版滤镜实现链接到测试程序，使用系统 GDI+ 核对 Gray8 白为零时的亮度输出、九像素线稿的两种极性和零填充，以及既有 RGB／BGR 图像往返。两套探针均返回零。五个 ISO 文件通过读回比对，整张 ISO 的 SHA-256 为 `64f4e413ef4df4955a03558ea6c72af0106d012553efca9db64d52097d89b27d`。两台来宾已关机，原光盘和配置的摘要复核通过。[验证 ISO](../../../toolchain/windows-driver-lab/wia-filter-gray.2dG5y5/m1136-gray-filter.iso) · [x86 控制台抄录](../../../toolchain/windows-driver-lab/wia-filter-gray.2dG5y5/x86-console-transcription.txt) · [x64 控制台抄录](../../../toolchain/windows-driver-lab/wia-filter-gray.2dG5y5/x64-console-transcription.txt) · [恢复记录](../../../toolchain/windows-driver-lab/wia-filter-gray.2dG5y5/restored-vm-files.txt)

## 独立扫描器的彩色 RAW 流

基线为 `db64c90`。通过独立 COM CLSID `0820FCB8-4B73-4D18-B73C-C62F6B5410EC` 选择扫描器 RAW 路径。它读取完整的 24 位 RGB 或 BGR 图像，核对格式头、对齐行跨度、图像长度和流结尾。RGB 在送入 GDI+ 前转换为 BMP 的 BGR，输出再还原 RAW 的色序和行序。输出保留两轴 DPI，清零行填充。普通 RAW 下载使用采集器已应用的旋转，预览旋转 90 或 270 度时交换 DPI。旧 CLSID 继续提供已核对过的原厂头行为。[RAW 流处理](../../../driver_reimplementation/native/image_filter_raw.c) · [RAW 头处理](../../../driver_reimplementation/native/image_filter_raw_header.c) · [微软 RAW 传输](https://learn.microsoft.com/en-us/windows-hardware/drivers/image/raw-format-data-transfer)

Mac 的 15 项回归通过，主机使用独立采集器合成传输生成的 11 种彩色 RAW 核对新滤镜输入，覆盖 RGB、BGR、四向旋转、非对称 DPI 和长条选区。Pi ARMv6 通过 61 个默认适配场景、61 个既有 COM 场景和 14,404 项原厂头数值检查。新场景涵盖截断、尾部、偏移或行跨度不符时拒绝，并检查坏 RAW 预览未申请应用输出流。[采集器接口对照](../../../toolchain/windows-driver-lab/wia-filter-scan-raw.SkKfY7/acquisition-contract.json) · [Pi 回执](pi-validation/20261129-205058-04adf4/ssh.stdout)

x86 和 x64 WinPE 原生运行同版 DLL 的两个 COM 类工厂。探针另将同一实现链接到测试程序，经系统 OLE32 和 GDI+ 将自上向下的 RGB 与自下向上的 BGR 各往返一次。两份 300×150 dpi 输出的完整头部和像素逐字节匹配，行填充正确清零，两台来宾均返回零。测试 ISO 读回核对 5 个文件，SHA-256 为 `0b5c282d5ee8503c7f9fbdf6345e66aff12824bd8997dc5112163d7c315f0c13`。两台来宾均已关机，原光盘及配置摘要已复查。[验证 ISO](../../../toolchain/windows-driver-lab/wia-filter-scan-raw.SkKfY7/m1136-raw-filter.iso) · [x86 控制台抄录](../../../toolchain/windows-driver-lab/wia-filter-scan-raw.SkKfY7/x86-console-transcription.txt) · [x64 控制台抄录](../../../toolchain/windows-driver-lab/wia-filter-scan-raw.SkKfY7/x64-console-transcription.txt) · [恢复记录](../../../toolchain/windows-driver-lab/wia-filter-scan-raw.SkKfY7/restored-vm-files.txt)

## 初版接线记录

2026-11-26。**整个驱动仍未完成。** 本轮将可移植滤镜接到系统属性、内存流、BSTR/PROPVARIANT、既有GDI+处理核心及RAW包装，并按原名/序号导出类工厂。两架构模块、测试和源码包已经构建。**所有执行测试使用合成Windows/GDI/WIA接口；没有执行Windows PE、真实GDI+图像或设备扫描，也没有安装驱动。**

[源码包](m1136-image-filter-default-partial.zip)、[构建说明](BUILD.md)、[包摘要](package-result.json)、[最终核对](final-check.json)。产物名为`m1136_image_filter_partial.dll`，不是可直接替换的完整HP安装包。

## 新接通的调用路径

新增[系统适配](../../../driver_reimplementation/native/image_filter_com_win32.c)与[ABI声明](../../../driver_reimplementation/native/image_filter_com_win32.h)：

- IWiaItem2的FindItemByName/GetItemCategory，IWiaPropertyStorage的QueryInterface/ReadMultiple/WriteMultiple；分别检查VT_I4、VT_BSTR、VT_CLSID，复制名称后清理返回值，配对释放自己的接口引用。
- CreateStreamOnHGlobal(NULL, TRUE)、进程堆、SysAllocString/SysFreeString和PropVariantClear；没有增加HP组件或MSVCR90依赖。
- Apply入口按原机器码写属性数值ID`0x11803`、VT_I4值1、first named ID `0x1002`；不猜测该私有属性的名称。
- DllCanUnloadNow1、DllGetClassObject2、DllRegisterServer3、DllUnregisterServer4；原CLSID保持一致。两个注册入口按原包返回S_OK而不注册设备，INF/签名/安装仍需实现和验收。

[RAW头转换](../../../driver_reimplementation/native/image_filter_raw_header.c)和[流处理包装](../../../driver_reimplementation/native/image_filter_raw.c)实现RAW→临时BMP→既有处理核心→临时BMP→应用RAW；非RAW直接进入既有处理核心。全链路统计确认写出的字节，拒绝短读、短写、越界计数和预算超限，不重放失败写入。

预览复用了[COM入口](../../../driver_reimplementation/native/image_filter_com.c)，新增可选预览服务。**先完成RAW验证和输入转换，再调用应用GetNextStream**，与原包顺序一致；坏RAW不会触发应用申请输出流。应用回调失败时清理已确认拥有的临时资源，失败且返回非空接口时保留对象并阻止卸载。此前的注入服务测试继续保留原有回退路径。

## 原始证据和保留的特殊行为

[原包契约](original-contract.json)固定两份DLL摘要、每架构8个函数的反汇编/摘要、DPI常量及Apply参数。此前COM虚表、GUID和导出核对仍由上一阶段保留的原始证据支持。

- 两架构DPI常量的数值相同，为`10320609/262144`；x86将它以double存储并保留x87中间精度，x64执行单精度转换/乘除。300dpi在两种模式下分别得到11810与11811像素/米。x86换算使用有界整数计算，避免引入旧运行库除法辅助函数。
- RAW输入要求WRAW/version0x10000/header80、24位、3通道、前三通道各8位、无压缩且无调色板；DataType、BytesPerLine及RawDataOffset按原实现不参与重排，头后剩余数据一直复制到EOF。
- RAW→BMP保留原bfSize=14及LineOrder决定正负高度的写法。BMP→RAW保留BytesPerLine=width×3、DataType=6、复制BGR及BMP padding，并将biSizeImage同时写入PhotometricInterp与RawDataSize。**后者由两架构指令确认，不是文档规定的理想字段值。** 处理核心输出BMP的DPI为零，转换后的RAW也为零。
- RAW输出从应用流当前位置写，BMP处理核心从流末尾写；两个带前缀的流测试分别验证这一差别。

微软[RAW头定义](https://learn.microsoft.com/en-us/windows-hardware/drivers/image/wia-raw-data-header)用于核对字段偏移与含义；[RAW传输说明](https://learn.microsoft.com/en-us/windows-hardware/drivers/image/raw-format-data-transfer)用于区分标准字段和本包保留的行为。没有用规范期望替换已经确认的原包输出。

## 验证证据

- [本机最终结果](host-final-result.json)：11项通过。优化/ASan+UBSan各50个默认接线场景、61个既有COM场景、1个既有处理核心集成及50个既有核心场景；另有两种模式DPI/PPM独立数值对照和头验证。
- 新默认场景从四个DLL入口开始，经真实适配代码、属性读取、缓存/预览、RAW包装及既有处理核心，最终写应用流；GDI+/OLE/Windows/WIA对象是替身。检查输出头和完整24字节预定像素、200005字节多段输入、流位置、引用与清理、脏失败、字符串复制/清理失败、短写及预览顺序。**不证明真实解码、调色、纠偏或旋转效果。**
- [Pi摘要](pi-summary.json)：15份上传源码，50个新场景、61个既有场景、14404次头转换数值对照；完整头摘要与本机独立生成的预期值一致。uid1000/ARMv6/32位，没有root、USB、服务修改或私有图像访问。
- [静态PE检查](windows-audit.json)：x86 DLL24576字节、x64 DLL27136字节，两客户端各3584字节；DLL只导入GDIPLUS、KERNEL32、MSVCRT、OLE32和OLEAUT32的33个系统入口。原四个名称/序号、无入口DLL及x86/x64固定布局通过。
- x64 DLL53条、客户端1条展开记录，并核对导出、只读数据中的代码指针及其尾跳转；叶函数另作有界检查。静态检查不证明Windows实际展开行为。
- [包内源码复建](source-only-rebuild/result.json)：23份源码/说明/许可证，四个PE逐字节一致，包内九项测试再次通过。客户端只验证COM ABI和无设备路径，目前仅交叉编译，未运行。

## 修正记录与仍开放的范围

初版x86链接报告缺少`__alldiv`，已用等价有界整数除法消除依赖，首轮目录保留。复核时发现RAW预览先申请应用流的顺序不符合原包，已在交付前修正，并增加坏RAW零应用回调及回调失败清理测试；修正前的构建、包和验证记录以`before-preview-order`后缀保留，不作为最终通过证据。

返回类型检查、正尺寸/溢出/64MiB流预算、清理失败阻止卸载等是明确的防御性差异；GDI+内部内存不受该预算硬限制。方法及后端调用仍要求串行/不可重入，原子引用不代表完整多线程COM验收。注入服务结构及内部job扩展是临时私有API变化，公开WIA虚表和固定结构保持原布局。

下一步仍需Windows上的类工厂/应用流/GDI+实际运行、WIA服务桥接与非敏感实扫，以及完整SDK算法、UI、安装/签名、更多设备模式和恢复验收。完整驱动目标未缩减，也未标记完成。
