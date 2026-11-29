# Windows DEVMODEW 转换

基线提交 `f4a07ff`。独立配置 DLL 增加 `DrvConvertDevMode`。同线程将原样 UTF-16 队列名传给 Windows，读取队列当前的 W 模式和实际 DataFile，并验证写入契约。空输出或短缓冲返回所需大小和 `ERROR_INSUFFICIENT_BUFFER`。正常尺寸查询、数据校验、分配或打开队列失败时均释放已取得的资源。[Microsoft DrvConvertDevMode 契约](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/winddiui/nf-winddiui-drvconvertdevmode)

- `CDM_DRIVER_DEFAULT` 返回可用的当前队列模式，或从 SDD 生成默认模式。
- `CDM_CONVERT` 按调用方输出结构的版本确认目标为当前独立驱动版本，再将受支持的源公开字段合并入目标配置。支持短版旧 W 公共模式，以及当前格式的同址输出。其他目标版本会得到 `ERROR_NOT_SUPPORTED`。
- `CDM_CONVERT351` 输出当前驱动格式，采用 SDK 在没有 NT 3.51 专用格式时规定的回退。
- 兼容私有区保留省墨和 RET 两个已定位选项。在私有长度、版本字段、首部与旧校验和匹配后读取。其余私有配置以目标队列为基底，合并后重算校验和。RET 选项得以保留，最终 ZJS 的 RET 行为仍沿用现有编码路径。
- 修复新生成的默认 W 模式中名称槽未初始化的尾部字节，使生成结果与缓冲区原有内容无关。本机回归最初在比较两个默认路径的完整字节时发现差异，修复后通过。

原 SU x86 为 `f10a693f5f04053fc14109501d49c390b8ca1218bcea7218015737b0d438010c`。静态核对其 `DrvConvertDevMode` RVA `0xe820`，原模式 1 使用文档属性查询大小后对输入执行固定长度复制，模式 2 跳转至失败返回。独立实现采用 SDK 契约，并通过现有 SDD 和公开字段校验迁移。未在 Windows 执行原入口或独立入口。

本机 O2 与 ASan/UBSan 通过 18 项调用，覆盖默认复制、保存的队列默认值、旧格式、兼容私有偏好、损坏私有校验、同址、未知目标版本、短缓冲、内存不足、SDD 读取故障和句柄清理。两份 SDD 的队列模型、原 GC 六个能力列表、624 项几何和 A4 合成作业均复测通过。双架构安装候选在 PE 清单中检查新增导出，两次构建逐字节一致。

Pi ARMv6 ELF32 的 O0 和 O2 均通过独立 SDD 的 18 项转换调用及队列模型。

本机测试可沿用队列报告中的编译命令，分别将独立和原 SDD 作为参数。[队列模型重建](../print-queue-win32/REPORT.md) [Windows 候选包构建](../print-installation/REPORT.md)

配置属性页、其他私有选项、实际 Windows 队列及完整设备验收仍开放。
