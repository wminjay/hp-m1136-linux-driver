# Windows 横向打印

基线为 `3cafef4`。打印首选项新增 Portrait 和 Landscape。应用确认后，现有模式校验保留公开 `dmOrientation`，文档事件按纸型构造横向 PDEV 几何。处理器根据每页 W DEVMODE 将逻辑横页点阵旋转后写入固定送纸方向的 PJL/ZJS。同一作业可含两种方向，纸型、纸盒、份数、省墨和设备轴 DPI 仍由该页模式决定。现有半色调以逻辑页左上角为原点，转动后的行填充保持白色。

原 GC 的选择器入口 `0x1009b490` 对同一个受控页面上下文，在旋转标志位 8 未置位及置位时分别返回 270° 和 90°。本阶段执行了这两个原指令分支。页面上下文由测试提供，角度计算由原指令执行。已对照的 DevParams 根据私有区 +0x180 的位 1 产生该标志，GC 几何按对应方向重排物理边距。新配置 DLL 从默认或传入的私有模式报告相同角度，生产处理器使用相同方向。[原参数计算](../print-devparams/REPORT.md) [原几何计算](../print-context/REPORT.md) [Windows DeviceCapabilitiesW](https://learn.microsoft.com/windows/win32/api/wingdi/nf-wingdi-devicecapabilitiesw)

## 验证

- 本机优化与 ASan/UBSan 均通过。属性页改变方向及 Letter 后，`DrvDocumentEvent` 输出的模式仍为横向，PDEV 宽大于高。应用、取消、只读和旧模式回归通过，六个能力列表继续与原 GC 参考字节一致。
- 一份两页作业混合纵向和横向，横页为负行距，含灰阶及彩色测试像素。默认与反向横页的完整 PJL/ZJS 分别匹配由独立坐标表生成的点阵参考。19 个分配失败点均回收分配并拒绝发布。
- 三张 4800×6827 的纵向 A4 页面继续生成 1295 字节 PJL/ZJS。624 项原几何对照及两条 SDD 模式入口复测通过。
- Pi ARMv6 的 O0 和 O2 均通过队列及同一处理器和点阵模型。
- 两次 Windows x86/x64 打包的驱动目录和清单逐字节一致，当前候选位于 `toolchain/windows-driver-lab/m1136-print-landscape.ZcvelH/candidate/driver`。

在项目根用 `.venv/bin/python analysis/reimplementation/print-landscape/reference.py` 复核原选择器。用既有[队列与属性页](../print-document-ui/REPORT.md)和[处理器模型](../print-processor-win32/REPORT.md)命令复测新实现。旋转阶段临时保留同一横页的输入与输出点阵。Windows 应用、实际 Spooler 和物理纸张方向待验收。
