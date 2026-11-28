# Windows USBSCAN 扫描传输层

已实现独立 Windows x86 扫描传输库，补上原包使用的 SetupAPI 发现、设备打开和重叠 I/O 路径。**尚未在 Windows 执行，也未接入 TWAIN 采集后端；没有真实扫描或完整驱动完成结论。**

## 实现与原始依据

[`scanner_usb_win32.c`](../../../driver_reimplementation/native/scanner_usb_win32.c)提供9个C入口：发现指定序号的匹配路径、打开、开始读/写、设置超时、等待、请求取消、取回读取结果、确认完成和关闭。当前路径限定为 M1136 的 VID03f0/PID042a、MI02及扫描接口GUID，单次传输上限1MiB。只返回发现的路径，不在枚举时打开设备；这里没有实现跨进程仲裁或序列号的独立硬件读回。

原始来源为已取得的 x86 `M1130.ds`，SHA256 `da1d5d74d3bde07df85f4fe6792520712b8414766aed06e982914663d4671253`。[静态契约记录](original-contract.json)与旁边的指令快照保留：

- `0x1005c030` 的接口GUID为 `6bdd1fc6-810f-11d0-bec7-08002be2092f`。
- 打开路径使用读写权限 `0xc0000000`、共享读1、OPEN_EXISTING3和FILE_FLAG_OVERLAPPED `0x40000000`。
- 32位 OVERLAPPED 为20字节，接口数据结构28字节；接口详情固定部分大小6。
- `0x1000f840` 的超时请求使用 `0x8000202c` 和12字节输入。三个字段的单位为秒；0表示持续等待，本实现接受0至214的显式值，与微软的[超时结构](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/usbscan/ns-usbscan-_usbscan_timeout)及[控制码说明](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/usbscan/ni-usbscan-ioctl_set_timeout)对照。

USBSCAN 的块传输依据微软的[USB扫描驱动接口](https://learn.microsoft.com/en-us/windows-hardware/drivers/image/usb-driver)。新库依赖系统 KERNEL32/SETUPAPI 和已绑定的USB扫描类驱动，没有实现或安装新的内核驱动。

## 请求与内存生命周期

每个context只允许一个未确认的操作。写入前复制调用者数据，读取使用自有缓冲区；OVERLAPPED和异步计数存储也由context持有，等待超时后仍有效。只有成功完成才公布有效计数；写短、失败或不合理计数使协议context停止接受下一条请求。没有隐式补发、续写或设备复位。

等待超时/等待失败不等于操作完成。取消使用兼容XP的 `CancelIo`，检查调用线程并只发起一次；随后仍需观察原请求。取消与正常完成竞争时保留实际成功结果。依据微软的[CancelIo](https://learn.microsoft.com/en-us/windows/win32/api/ioapiset/nf-ioapiset-cancelio)和[GetOverlappedResult](https://learn.microsoft.com/en-us/windows/win32/api/ioapiset/nf-ioapiset-getoverlappedresult)契约，不能把取消请求当成缓冲区已释放。pending时拒绝关闭，关闭失败保留context且不自动重试。调用者仍须串行化，不支持卸载DLL后保留请求或SEH恢复。

## 验证结果

- [本地4项组合验证](validation-20261126-122510/result.json)通过：新传输层优化/ASan+UBSan各16组，既有TWAIN核心两种构建各12组。测试执行实际C实现，Win32 API由合成替身提供。覆盖异步缓冲区延迟访问、短写、失败计数、取消成功/失败/竞争、错误线程、无效等待、设备路径边界、能力外的控制请求及关闭失败。
- [Pi ARMv6/32位](pi-validation/20261126-122511-3c3ef2/ssh.stdout)通过16组合成Win32 API场景；compile/fixture/SSH wait均为0。普通uid1000，无root、USB、服务变更或Windows PE执行。32位C运行不能替代Windows系统API验证。
- [最终x86 PE静态核对](windows-x86-20261126-b/static-verification.json)通过。DLL7680字节，SHA256 `24094965078e0ab1aa9f9252fd795ac843b2398aa89ced4eb84ce0ed568cc5ae`；9个C导出、19个系统API导入，无CRT、TLS、延迟导入、自动入口或可写可执行节。源码与本地/Pi测试版本一致。
- 第一轮[测试失败记录](validation-20261126-122048/result.json)保留：合成提交函数未刷新模拟GetLastError，导致重置失败后的pending测试误报，已修正替身。第一轮[链接失败记录](windows-x86-20261126-a/link.stderr)也保留：cdecl别名重复加下划线，改为标准DEF名称后通过。

[源码与部分传输DLL包](m1136-scanner-win32-partial.zip)含完整对应源码、构建工具、合成测试、GPL全文与[构建说明](package/BUILD.md)。本轮使用显式clang/dlltool/lld路径，没有安装工具或更改默认链接。包内DLL是调用库，没有已连接的TWAIN后端或安装器。

## 下一步与未完成范围

接入原生扫描消息编解码、LOCK/SET/START/图像/RELEASE会话和像素组装，再绑定TWAIN快照取得/释放回调。现有 [`twain_win32.c`](../../../driver_reimplementation/native/twain_win32.c)仍返回未绑定后端的NODS，没有因为新增这个DLL而开始扫描。完整能力协商、Windows上的设备识别/端点行为、DSM/WIA、并发与异常恢复、x64和系统安装仍开放。

Pi独立图像扫描、纸面确认及隔离Windows环境继续待验收，矩阵U01/S04/S06和整个驱动目标保持未完成。
