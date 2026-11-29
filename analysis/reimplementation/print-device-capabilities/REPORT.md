# Windows 打印设备能力

基线提交 `5225eb6`。队列配置 DLL 导出 `DrvDeviceCapabilities`，通过真实队列的 DataFile 和现有 SDD 解析器答复。纸型 ID、尺寸和名称使用同一纸张顺序，纸盒和介质也以各自的同一列表答复编号与名称。尺寸为纵向纸张的 0.1 mm 数值。定长 UTF-16 名称使用 Windows ACP 转换，并在列表完整后写入调用方缓冲区。没有输出缓冲时返回列表项数。[Microsoft DrvDeviceCapabilities 参数契约](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/winddiui/nf-winddiui-drvdevicecapabilities)

字段掩码、公共和私有字节数、规范与驱动版本取自队列默认 W 模式。模式支持设备份数时返回原 GC 的上限 999。独立打印能力为单面、单页布局、纵向、黑白。候选数据文件公布自动和手动进纸、普通纸以及 600×600 dpi 的输入设置。真实纸面、设备份数最大值、额外布局、应用交互属性页和其他配置导出继续开放。

## 对照

`reference.py` 在明确的队列、配置文件与系统服务替身下执行原 GC x86 的 `SDDMDeviceCapabilities` RVA `0x9b490`。该函数是原 SU 配置 DLL 通过动态导出选择的实现。验证九个原标量，包括有复制字段时的上限、原模式双面标志和尺寸版本。六个列表选择器分别验证查询项数与写入缓冲，保存纸型、尺寸、纸盒、纸盒名称、分辨率、纸张名称。原 ANSI 槽在测试中按 SU 的方式转为 UTF-16，原列出的名称均为 ASCII。夹具 SHA-256 为 `62e9f881fd2abdfb31f6c5c23ed64f5de0b836573e1333f2573c2c819d9eb5a8`。

本机优化与 ASan/UBSan 中，使用原 SDD 的六个列表与原 GC 夹具逐字节一致。独立候选的本机模型检查同序的 18 个纸型、定长名称、纸盒和普通纸、版本、单面等能力，并确认缺失末项名称时未写入调用方缓冲。候选的两条 W 默认模式入口仍产生预期的 A4 合成输出，624 项纸张几何回归通过。打包工具验证新导出及双架构 PE 的系统依赖。

Pi ARMv6 ELF32 的 O0 和 O2 均通过独立 SDD 的合成队列模型。Windows x86/x64 候选两次构建的文件和清单逐字节一致。

## 重建

队列测试使用上一阶段的本机构建命令。第一个实参可传入独立 SDD 来验证候选。用原 SDD 并传入额外的原输出夹具路径可执行逐字节对照。[本机队列模型构建](../print-queue-win32/REPORT.md)

```sh
scratch=$(mktemp -d /tmp/m1136-device-capabilities.XXXXXX)
.venv/bin/python analysis/reimplementation/print-device-capabilities/reference.py \
  --output "$scratch/expected.bin"
```

Windows 队列注册、原生应用调用、签名与设备验收尚未执行。
