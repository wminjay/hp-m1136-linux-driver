# TWAIN 原生会话与内存传输增量

已实现独立 C 会话核心、Windows x86 数据源入口和直接调用入口的测试客户端。**完整驱动尚未完成；当前 Windows 数据源没有真实扫描后端，也没有在 Windows 运行。**

## 本轮实现

[`twain_core.h/.c`](../../../driver_reimplementation/native/twain_core.c)实现逻辑打开/关闭、应用身份检查、状态与错误消费、事件驱动的传输就绪、图像信息、分块内存传输、单页结束/取消和快照释放。可移植后端接收完整、不可变的 Gray8 或 RGB24 快照；只复制已提供的像素、行和 padding，不生成替代图像。输出缓冲区只接受应用拥有的指针方式；最小16384、最大2147483647、建议2097152字节。

能力子集包括 XFERCOUNT、COMPRESSION、PIXELTYPE、UNITS、XFERMECH、SUPPORTEDCAPS、UICONTROLLABLE、X/YRESOLUTION 和 BITDEPTH。返回容器由应用释放，SET 输入仍由应用拥有。像素格式和分辨率属于固定后端配置，不能据此宣称已发现或实现设备完整能力。快照取得或释放结果不明确时保留未知状态，不继续读图或重试释放。

[`twain_win32.c`](../../../driver_reimplementation/native/twain_win32.c)导出 `DS_Entry`，序号1、x86 stdcall 五参数，与研究的原始入口一致。Windows 适配器使用 GlobalAlloc/Lock/Unlock/Free 和 PostMessageW。当前默认配置为150dpi Gray8，采集后端未绑定；无界面 Enable 返回 NODS，不会启动设备扫描。

## 核对与测试

- [本地优化与 ASan/UBSan](host-validation-20261126-120826/result.json)：两种构建均通过，每种实际运行12组 C 场景。覆盖 Gray/RGB 全行分块、末块与偏移、边界哨兵、错误缓冲区、事件、能力容器、取消及取得/释放失败。
- [Pi ARMv6/32位](pi-validation/20261126-120242-728f0b/ssh.stdout)：同一核心与 C 测试源码通过12组，compile/fixture/SSH wait均为0。普通uid1000运行，只有合成快照，没有root、USB、服务或Windows PE操作。
- [公开头文件对照](header-oracle/result.json)：在Windows x86目标编译下，11个公共结构大小、关键字段偏移、常量和入口类型对照通过。依据固定版本的[TWAIN 1.9官方头文件](https://github.com/twain/twain-specification/blob/ccfcdc65bc5d27923297920c986b65b032ec366f/versions/1.9/twain.h)；[来源与摘要](../../reference-source/twain-contract-20261126/sources.json)保留。产品使用自有最小声明。
- [PE静态核对](windows-x86-20261126-c/static-verification.json)：数据源7168字节，SHA256 `1eea64f015a1f5b704323c37b330db2596d6eb2d1fcb20f5081bb49ae0dd973d`；客户端4096字节，SHA256 `600939d641565b514df8b793c3c7e5d22a7d79f42034ff7d55c8f8f4dabc450d`。核对导出名称/序号、观察到的 `ret 0x14` 入口尾声、导入和当前源码摘要。没有CRT导入、TLS、延迟导入或可写可执行节。静态结果不等于Windows ABI运行验收。

[Windows源码与测试包](m1136-twain-x86-partial-tests.zip)包含数据源、测试客户端、对应源码、构建工具、GPL全文与[运行说明](test-package/WINDOWS-RUN.md)。客户端只测未绑定后端的直接导出调用，不注册DSM、不安装驱动、不扫描；尚未执行。构建使用明确工具路径及lld子进程专用库路径，本轮没有安装工具或切换系统默认链接。

原始依据为已取得的 `M1130.ds`，SHA256 `da1d5d74d3bde07df85f4fe6792520712b8414766aed06e982914663d4671253`。入口函数静态范围1858字节；身份156字节、状态/传输状态检查及内存预算来自对应反编译和指令。原包依赖的LEADTOOLS图像算法没有被此快照核心替代实现。

## 仍需完成

真实扫描后端接入、独立实扫图像、完整能力协商/区域/多页行为、BW1、句柄/原生/文件传输、预览与界面、TWAIN2回调、跨进程设备仲裁、并发和异常生命周期，以及隔离Windows中的DSM与应用兼容仍开放。原始数据源对错误DG强制清理/改状态等特殊行为尚未复现；当前实现也未复刻其命名mutex和应用特定图像裁剪。

本轮只推进矩阵S06的会话与内存前端子项，不关闭S06、完整扫描或整个驱动。WIA、打印Windows外层、SDK算法、x64、安装/卸载及长期恢复仍需继续验收。扫描玻璃原稿和Windows测试环境尚未确认；没有把合成像素计为实扫结果。
