# Windows 打印属性的公开 DEVMODEW 合并

`DrvDocumentProperties` 新增非交互式 `DM_IN_BUFFER | DM_OUT_BUFFER`。由当前队列默认值生成工作副本，仅把应用通过 `dmFields` 指定且驱动能力支持的公开字段写入副本，再由现有 GC/SD 校验和私有校验和生成例程处理。应用选择标准纸型且省略尺寸时，使用 SDD 纸张尺寸更新未提供的字段。队列私有设置作为合并基底。工作副本完成后才写回应用，允许输入和输出指向同一缓冲区。[DocumentProperties 接口契约](https://learn.microsoft.com/windows/win32/printdocs/documentproperties)

本机 O2 和 ASan+UBSan 模型使用实际 M1136 SDD，验证 600 dpi 队列应用 Letter、横向和三份设置，忽略该配置未公开支持的 1200 dpi 字段。同址合并将越界方向和份数恢复为有效默认。输入公开区短于声明字段时返回失败，整个输出保持原值。既有 480 组 SU、GC、SD 对照重新通过。x86 与 x64 DLL 重新链接，本阶段的合并分支尚未在完整 Windows 队列调用。

本阶段直接遵循 Windows 公开合并契约，原版私有合并、升级转换、交互属性页以及 GDI/spooler 回调验收继续开放。

重建沿用[队列配置 DLL 构建说明](REPORT.md)。队列模型同一命令同时运行原队列、装载、事件路由与新合并测试。
