# HPM1210LM基础端口与作业层

2026-11-26。新增独立[基础核心](../../../driver_reimplementation/native/language_monitor_base.c)、[接口/状态](../../../driver_reimplementation/native/language_monitor_base.h)和[Windows后端](../../../driver_reimplementation/native/language_monitor_win32.c)。实现基础Open、StartDoc、Write、Read、EndDoc、Close及非零ControlID数据委托。**这不是完整语言监视器，也不是完整驱动。** 原包的PJL、状态/IPC、注册表、线程覆盖和两个原名工厂尚未实现；未运行Windows PE、spooler作业或真实打印。

[源码测试包](m1136-language-monitor-base-partial.zip)、[包摘要](package-result.json)、[构建说明](BUILD.md)、[最终核对](final-check.json)。包包含10份源码/说明/许可证、四个部分PE，共22个ZIP条目。DLL只提供七个临时`M1136LM*`入口，不导出或冒充原InitializeMonitorEx/InitializePrintMonitor。

## 原包接口与本轮实现

[原始契约](original-contract.json)固定两份2012 HPM1210LM.dll的摘要、两个导出、MONITOREX前缀、13槽表、覆盖表和27份函数/入口边界跨度。少数x86尾跳转回调没有被反编译器标为完整函数，证据按相邻已知入口封边；没有把丢失的隐式参数当作真实调用签名。

- 原导出为InitializeMonitorEx1和InitializePrintMonitor2，后者返回MONITOREX。原Monitor成员宣告56/112字节，即14槽前缀；当前Windows头还可追加Xcv成员。本轮只声明已取得材料中的前缀。
- 原InitializeMonitorEx复制13槽公共基础表。NT提供者在索引9插入AddPortEx，将GetPrinterDataFromPort移到索引12；原包移回内部索引11并清空内部超时槽。新核心将两种输入规范到自己的状态，分别按真实的13槽和14槽结构测试。
- 原公开表的七个活动回调都被上层覆盖表替换；本轮实现的是这些覆盖回调继续使用的基础委托层，未声称覆盖层已经复刻。
- Open借用下层端口表，保存下层自己的端口句柄；Start打开打印机句柄、记录作业/线程，NT下对DOC_INFO_1清掉OutputFile后调用下层。DOC_INFO_2的DI_CHANNEL、OutputFile及线程标记按原分支处理。
- Write/Read/Data完整转交缓冲区、长度及返回计数；Data的零ControlID或下层失败按基础实现返回参数错误。基础End保留忽略下层End/SetJob失败及条件提交命令7的规则，同时保留结果诊断，**不把该返回值当作设备出纸完成**。
- Windows默认后端查找已加载SPOOLSS，回退WINSPOOL.DRV，解析OpenPrinterW/ClosePrinter/SetJobW；使用CP_ACP名称转换。未静态导入HP或spooler DLL。缺模块/符号返回明确错误，避免原始空函数指针调用。

微软[MONITOR](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/winsplp/ns-winsplp-_monitor)、[MONITOREX](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/winsplp/ns-winsplp-_monitorex)和[DOC_INFO_2](https://learn.microsoft.com/en-us/windows/win32/printdocs/doc-info-2)用于核对公开字段及约定。具体复制长度、表槽移动和错误分支以本包两架构指令为依据，不把MONITOR2的额外实例参数加到原接口。

## 验证

- [本机结果](host-final-result.json)：优化及ASan/UBSan各49个场景通过，涵盖正常/ANSI模型、NT输出文件过滤、DI_CHANNEL及线程身份、下层计数与返回值、状态引用、空/脏接口、缺函数、短写、越界计数、清理失败、重复开/关和重入。
- [Pi结果](pi-summary.json)：26.555秒、ARMv6/32位、5份上传源码，一次编译及49次执行全部wait0，SSH wait0。使用合成端口、打印机及Win32 API，未执行root、USB、服务、队列修改、物理打印或私有图像读取。
- [静态PE检查](windows-audit.json)：x86 DLL6656字节、客户端4096字节；x64 DLL7680字节、客户端4608字节。DLL静态导入五个KERNEL32入口，客户端七个；没有原监视器工厂导出、TLS或延迟导入。
- x64 DLL18条、客户端1条展开记录。除DLL导出与只读代码指针外，另[追踪客户端安装在栈上的五个回调](client-callback-audit.json)，分别核对展开记录或有界叶函数。**静态检查不等于实际Windows栈展开证明。**
- [包内源码复建](source-only-rebuild/result.json)：四个PE逐字节一致，包内两项/两配置回归再次通过。ABI客户端使用合成下层端口，不调用真实StartDoc、OpenPrinter或SetJob，目前尚未执行。

旧滤镜、WIA、TWAIN、扫描及打印核心源码保持本轮基线不变。第一次端口表建模仅使用14槽，复核两架构NT重排代码后补入真实13槽输入；修正前构建与测试以`before-legacy-table`后缀保留，不作为最终兼容证据。

## 差异、限制与后续

新实现为调用方持有的状态，要求调用串行；未知句柄输出、失败写入、异常计数和失败清理锁住状态，无自动重试/恢复。调用方必须保留状态、代码模块和后端；完整监视器还要接管这一生命周期。活跃作业的Close返回BUSY，避免原基础层漏掉打印机引用或自动宣称已发送；只释放本方确认拥有的句柄，不复刻空句柄关闭和泄漏。这些是已列明的防御性差异。

默认Windows适配为NT/Unicode；ANSI/旧状态引用仅验证软件契约，不宣称Windows 9x运行通过。未实现ZSPOOL分支、旧模块缓存、worker事件等待/线程停止、PJL解析、状态通知、持久化、原始全局初始化、原工厂或spooler安装注册。其他打印参数、真实取消/断连和恢复仍需完整验收，P04不关闭。

本轮[UTM观察](windows-environment.json)仅表明当前注册列表为空，不能推出不存在其他Windows环境；Windows实际运行条件仍未确认。完整驱动目标及SDK/UI/安装/实扫等范围保持。
