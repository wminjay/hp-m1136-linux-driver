# Windows 文档打印首选项

基于 `6bc2e05`，独立 Windows 配置 DLL 新增 `DrvDocumentPropertySheets`。纸型与纸盒来自现有队列能力查询，份数采用队列支持的上限。省墨写入现有的私有 W DEVMODE。界面使用 Windows CPSUI 的树形页，当前控件标签为英文。[Microsoft 驱动入口文档](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/winddiui/nf-winddiui-drvdocumentpropertysheets)

初始值由队列默认值和可迁移的应用输入合并。调整纸型后由既有校验规则重算尺寸。页面在 Apply 回调校验并暂存模式，收到该页的成功结果后才写入调用者的输出缓冲区。取消或只读时保持输出原值。非交互尺寸查询会更新 `cbOut`，该字段由驱动写入。[DOCUMENTPROPERTYHEADER](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/winddiui/ns-winddiui-_documentpropertyheader) [CPSUI 回调参数](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/compstui/ns-compstui-_cpsuicbparam)

## 验证

- 本机 O2 与 ASan/UBSan 均通过独立 SDD 的合成队列模型。对原厂 SDD 重跑时，六个列表仍与已有原 GC 夹具逐字节一致。模型覆盖直接查询、默认值和合并、非法份数、取消、只读、页面注册失败及释放。确认 Letter、手动进纸、7 份和省墨后，测试经 `DrvDocumentEvent` 验证 W DEVMODE 到打印参数解析。
- Pi ARMv6 ELF32 上的 O0 和 O2 均通过独立 SDD 的合成队列模型。
- Windows SDK 10.0.19041 头文件用于核对九个 CPSUI 和文档结构。x86 和 x64 各通过 102 项大小、对齐及字段偏移断言。
- x86/x64 安装候选分别重建两次。安装目录与清单逐字节一致，构建器检查配置 DLL 的新增导出及导入。候选位于本地 `toolchain/windows-driver-lab/m1136-print-ui.dXRoCC/candidate/driver`。

在[本机队列模型构建](../print-queue-win32/REPORT.md)命令中加入 `-DTEST_PRINT_SHEETS` 和 `print_document_ui_win32.c` 可重跑新增用例。使用 `driver_reimplementation/native/m1136print.sdd` 验证安装候选数据。SDK 核对脚本见 [validate_abi.py](validate_abi.py)。

真实 Windows 上仍需验证属性页、应用回调、队列安装与纸面。管理用的 `DrvDevicePropertySheets`、非模态首选项和本地化仍开放。
