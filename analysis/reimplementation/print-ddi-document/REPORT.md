# 打印文档 DDI 与原 ZIMF 位图记录

## 失败后的 PDEV 迁移与重试

基线为 `e3816b5`。旧版先把端口地址复制到新 PDEV，再尝试迁移文档。新回归确认，活跃页令迁移失败时，旧版仍替换了新 PDEV 的空地址。修订暂存地址副本，文档迁移失败就释放副本，迁移成功才一并交接地址和文档。没有输出发生的失败可在旧文档上完成当前页或重试。[DrvResetPDEV 契约](https://learn.microsoft.com/en-us/windows/win32/api/winddi/nf-winddi-drvresetpdev) · [失败复现](../../../toolchain/windows-driver-lab/print-ddi-reset.na9sdZ/before.stderr)

故障测试覆盖活跃页、DEVMODE 分配失败、重置记录分配失败和重置记录部分写入后失败。前 3 种故障恢复后均可迁移并完成两页文档。部分写入后失败时，原文档只能通过中止释放，新 PDEV 保持原地址且没有取得文档，后续迁移尝试没有再次写入。[回归源码](../../../test_print_ddi_cases.c)

主机优化与 ASan/UBSan、Pi ARMv6 的 O0/O2 以及 x86/x64 WinPE 均通过相同文档模型。10 份既有参考文档的 46 页及其中 3 次正常切换仍逐字节一致。两个 WinPE 探针也加载对应候选 DLL，并通过一次实际 PDEV 资源迁移。四个故障场景由输出和分配替身触发。双架构打印候选已重建并核对包内摘要。完整 Windows 应用的 ResetDC 和实际 Spooler 作业仍待验收。本轮用纸 0 张。[主机结果](../../../toolchain/windows-driver-lab/print-ddi-reset.na9sdZ/host/validation.json) · [Pi 结果](../../../toolchain/windows-driver-lab/print-ddi-reset.na9sdZ/pi/validation.json) · [x86 WinPE](../../../toolchain/windows-driver-lab/print-ddi-reset.na9sdZ/result86.png) · [x64 WinPE](../../../toolchain/windows-driver-lab/print-ddi-reset.na9sdZ/result64.png) · [候选清单](../../../toolchain/windows-driver-lab/print-ddi-reset.na9sdZ/package/manifest.json)

## Windows 文档 DDI 续写已确认的短写

基线为 `c272b96`。文档 DDI 使用 `WritePrinter` 返回的已写字节数推进 ZIMF 缓冲区。成功短写后只发送剩余部分，每次写入前检查取消。失败、零字节成功或超过请求的计数都会使文档进入失败状态。回归覆盖部分已写入后的取消和下层失败，失败后没有后续输出。[WritePrinter 契约](https://learn.microsoft.com/en-us/windows/win32/printdocs/writeprinter) · [文档核心](../../../driver_reimplementation/native/print_document.c)

旧版核心在新的限长输出测试中结束文档失败。修订版将每次合成写入限制为 17 字节，10 个参考文档共 46 页仍与既有字节完全匹配，包含 3 次 PDEV 切换。主机优化和 ASan/UBSan、Pi ARMv6 的 O0/O2 以及 x86/x64 WinPE 都通过 47 个输出与取消场景、6 个分配故障及 21 个异常状态。[旧版失败](../../../toolchain/windows-driver-lab/print-ddi-short.jufaEG/before.stderr) · [主机结果](../../../toolchain/windows-driver-lab/print-ddi-short.jufaEG/host/validation.json) · [Pi 结果](../../../toolchain/windows-driver-lab/print-ddi-short.jufaEG/pi/validation.json) · [x86 WinPE](../../../toolchain/windows-driver-lab/print-ddi-short.jufaEG/result86.png) · [x64 WinPE](../../../toolchain/windows-driver-lab/print-ddi-short.jufaEG/result64.png)

双架构独立打印候选已重建。两个 WinPE 探针加载对应候选 DLL 并通过 PDEV 资源检查，文档写入使用合成输出。完整 Windows 的 GDI 队列、实际 Winspool 写入及实体出纸仍待验收。本轮用纸 0 张。[候选清单](../../../toolchain/windows-driver-lab/print-ddi-short.jufaEG/package/manifest.json)

## 初版文档实现

基线为 `622f7829a0cb0685234634ac140ed726a9ff84cd`，2131份输入源码已核对。新增独立 `print_document.c`，接入已有PDEV；现在提供10项设备/表面/文档DDI，原表24项及完整驱动仍未完成。旧GC/JBIG、PJL/ZJS及扫描生产代码没有修改。

## 本轮改变

DrvStartDoc 建立独立文档，写入ZIMF魔数；DrvStartPage 延迟刷出文档标签及页面开始记录，并将GDI管理的24bpp表面清为白色；DrvSendPage 发出完整位图、页面结束及该页DEVMODE元数据；DrvEndDoc 输出结束、页索引与关闭记录。不是输出空页占位：对照中每页包含确定性BGR像素，原流全部字节都比较，包含原始像素和行填充。

实现原32字节记录头、前记录长度、数据向量偏移、外部像素长度、紧凑/扩展标签、文档名/端口/私有DEVMODE、记录偏移表和逐页索引。DEVMODE元数据按原行为只导出dmSize+私有偏移的前缀，缩短副本内的dmDriverExtra；PDEV保留的完整输入不被修改。24bpp full-page位图使用原CopyBits生成的9号记录：40字节绘图命令、两点矩形、124字节描述及原始像素。支持正负行步长，要求尺寸与PDEV相符、像素范围在SURFOBJ的pvBits/cjBits内。

文档拥有自己的分配器、输出回调、DEVMODE和索引。ResetPDEV在页间迁移唯一文档对象，旧PDEV清除所有权，新对象保留原输出上下文。待刷文档只更新DEVMODE；已经开始的流写出5号配置记录。输出上下文和分配器必须存活到迁移后的EndDoc，默认Win32适配使用静态服务。活跃页面的迁移被拒绝；完整原异常/任意时点Reset行为未关闭。

每次实际输出至多64KiB，任何失败或短写都令当前文档失败，不自动补写、重试或重新输出魔数。清页和输出按块检查取消，传给EngCheckAbort的是当前SURFOBJ。ED_ABORTDOC清理文档且不伪造正常结束。创建初始输出失败时保留失败状态，重复StartDoc不能重放已输出字节。分配失败发生在对应记录发送之前；EndDoc失败会退休文档，调用方仍须处理作业失败/取消。

Win32输出保留原SD导入的 **HPM1210GC.dll!WritePrinter**，没有把ZIMF当设备就绪的RAW语言。原GC该入口在x64 RVA911a0，既可能转发系统WritePrinter，也可能按其全局模式进入上下文处理器；对应注册、数据类型和下游链路仍需验证。本适配仅接受普通非UNC端口、RawMode缺省/0；RawMode非零、无效类型或查询错误按错误返回。没有复制原GC实现到本模块，整个独立驱动仍依赖该输出路由/解释层的后续复刻。

## 原指令依据与已知差异

`original_document.py` 将原SD32按PE重定位装入0x12000000，与原GC32同时运行。SD的ZTag导入解析到原GC的实际标签函数；只将堆分配/释放、打印机查询、调色板和输出作为显式合成夹具。原代码没有逻辑修补，GC的memcpy/memset和标签指令实际执行。不是Windows装载器、真实spooler或设备。每次外部SD调用检查stdcall栈和非易失通用寄存器，完成后分配必须全部退休。

SD32为262144字节，SHA256 `54d1114392f917d0b25fa6e39e23b16b85b104e968a2aba43d84e98ea8db83aa`；GC32为794624字节，SHA256 `346efc7fba909b0a8f1d723478c2078f6ff8015e138cb617d92a2b84a789c1e6`。调用原EnablePDEV、四项文档DDI、CopyBits和ResetPDEV，得到10份完整流，共46页。覆盖零页/单页/多页、最多20页、三次配置迁移、UTF-16文档名/空名/NULL、正负步长、窄宽度、超过64KiB的图像和640×480合成页面。

合成夹具1174518字节，SHA256 `75e628451fafeb3114369e3806119d370f5070bc04e1413ae5d7ab1fb39a6962`；重新执行原指令得到全部输出与元数据一致。初期探针缺少设备表面iType时原CopyBits返回0；修正夹具为STYPE_DEVICE后返回1。这个原始探针失败保留，没有作为图像通过。

原SD在待刷文档阶段Reset会修改/迁移状态，却返回0；原指令实际确认。新实现在完成迁移后返回1，遵循公开成功契约。此差异明确保留，不能宣称所有原返回值/故障语义相同。初期模拟器bytearray/重定位导入解析问题、SDK宏重命名遗漏、Pi的严格缩进告警及源码包清单不匹配均保留为开发记录。

## 验证

| 平台 | 结果 | 证明范围 |
| --- | --- | --- |
| 本机O2、ASan+UBSan | 每版10份完整文档/46页/3Reset逐字节一致；34项I/O/取消、6项分配、21项无效状态及459次文档guard检查通过 | 同一生产DDI/文档核心，GDI和输出为替身 |
| Pi ARMv6/ELF32 O0/O2 | 同上，普通uid1000，新临时目录 | 实际32位构建/执行；没有root、服务修改或USB |
| WinPE x64 | 同上，DOC_MODEL 10/46/3、34/6/21、guard459；退出0 | 实际Windows Heap和64位C入口，文档输出仍为替身 |
| 原设备回归 | 各模型160份能力表对照、113场景、566次guard通过 | 原基础资源/边界/所有权回归 |
| WinPE真实设备资源复测 | 80个PDEV、480个hatch位图、560次已退休句柄检查、1对Reset通过 | 自身DLL及系统GDI资源；同实例六句柄不同 |
| 公开SDK布局 | x86/x64各198项通过 | 结构布局，不是x86原生执行 |
| 源码包隔离重建 | 双架构DLL/EXE共4个PE逐字节一致 | 不含原厂DLL、SDK、VM或用户图像 |

WinPE文档测试是客户端静态链接的生产核心加输出夹具；**没有调用生产GC.WritePrinter或真实spooler**。随后加载自身DLL（原GC仅为私有测试介质中的依赖），进行设备资源测试；没有注册HDEV、主表面真实关联或实际渲染。EngLockSurface/GetDIBits仍读回失败，hatch_readbacks=0；不把它计为像素通过。

WinPE执行的x64 DLL21504字节，SHA256 `3e3021836e2f05eb698be0e4119564c72574aba8017bf34c3836afdfb133a9b8`；客户端63488字节，SHA256 `50843ed611c4870ee6e6cf9593418be924dd29beeee8e85059b373fc06ba4d5c`。之后仅补充服务寿命/输出路由注释，源码包的当前源码重建仍与执行的PE字节一致。屏幕结果为人工转录，guest原始日志只在RAM目录，未冒充已导出的日志。结束时关闭自建命令窗口、恢复原ISO，EULA未接受、Windows未安装，原暂停VM未操作。

微软的[DrvStartDoc](https://learn.microsoft.com/en-us/windows/win32/api/winddi/nf-winddi-drvstartdoc)、[DrvSendPage](https://learn.microsoft.com/en-us/windows/win32/api/winddi/nf-winddi-drvsendpage)、[DrvEndDoc](https://learn.microsoft.com/en-us/windows/win32/api/winddi/nf-winddi-drvenddoc)定义文档/页面发送与取消责任，[DrvResetPDEV](https://learn.microsoft.com/en-us/windows/win32/api/winddi/nf-winddi-drvresetpdev)说明迁移后旧设备会被删除。本轮按这些契约处理成功、失败和所有权；不把模型当真实注册/输出验证。

## 剩余工作

ZIMF到最终打印流的独立解释/GC输出路由、原FED/字体/矢量与其余绘图hooks、完整DEVMODE和SD导出、RawMode/UNC等模式、banding/超大图像、完整异常/并发行为、注册HDEV后的GDI表面、真实spooler和打印处理器、安装/签名/卸载以及设备/纸面验收仍缺。PJL/ZJS核心尚未与这层ZIMF解释连通。本轮没有打印或扫描START。P01/P02与整个驱动目标保持开放。
