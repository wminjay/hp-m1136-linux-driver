# Windows 打印队列配置与事件导出

`m1136_print_config.dll` 导出 `DrvDocumentEvent` 及非交互式 `DrvDocumentProperties`。前置 CreateDC、ResetDC 事件使用传入的打印机句柄取得队列信息，经独立 SDD 解析、模式校验和包装生成供 PDEV 使用的 W 模式。后置事件退回先前由包装器分配的缓冲区。属性入口支持大小查询和默认 W 模式输出。现阶段绑定原 M1136 的 0x600 默认格式，交互设置、输入模式合并及其他原属性接口继续开放。

队列配置使用 `GetPrinterDriverW` 二级数据确定 DataFile，接受本地绝对路径或相对于驱动所在目录的文件名。使用 `GetPrinterW` 二级数据区分队列名称与驱动模型名称。与当前格式大小和校验匹配的队列 DEVMODE 优先使用，其余情况由 SDD 生成标准默认值。文件按有界长度读取，发现截断、尾部增加或元数据指针超出返回缓冲区时终止处理。[DRIVER_INFO_2](https://learn.microsoft.com/windows/win32/printdocs/driver-info-2) · [PRINTER_INFO_2](https://learn.microsoft.com/windows/win32/printdocs/printer-info-2)

`DuplexMode`、`AutoDuplex`、`ManualDuplex` 和 `CourierDark` 通过 `GetPrinterDataA` 读取完整 DWORD 并传给 SD 参数。Windows ACP、用户区域及系统版本从当前系统查询。完整队列配置覆盖、网络 DataFile、原 SU/GC 对象 ABI 及安装与签名仍待完成。[DrvDocumentEvent](https://learn.microsoft.com/windows-hardware/drivers/ddi/winddiui/nf-winddiui-drvdocumentevent)

## 证据

- 本机 O2 和 ASan+UBSan 的 Win32 API 模型使用实际 `HPM1130SD.SDD`，验证相对和绝对路径、队列查询缓冲区增长、部分读取、截断与增长检测、缺失/类型错误值、保存的默认模式与校验失败回退、CreateDC/ResetDC 前后事件以及 PDEV 模式消费。每版 50 次队列元数据调用、9 次文件关闭、28 次队列设置读取，测试结束时分配全部释放。既有 Win32 包装器模型复测通过。
- 两种 PE 架构的导出均为未修饰的 `DrvDocumentEvent` 与 `DrvDocumentProperties`，导入来自系统 kernel32、ntdll 与 winspool。x86 导入名通过本地 Windows 安装像的 SysWOW64 模块核对，x86 代码尚未执行。
- WinPE x64 10.0.19041.1288 实际装载 DLL、解析并调用两个导出，检查无队列、空后置事件及未支持事件的返回，卸载成功，`QUEUE_EXIT=0`。从来宾控制台确认 System32 找不到 `spoolsv.exe`。实际队列查询和 GDI/spooler 回调仍需完整 Windows。测试后恢复原安装光盘，许可框仍未勾选。[运行记录](windows-observation.json)

## 重建

`tools/build_print_queue_win32.py` 接受 `--arch x86|x64`、`--output`、`--clang`、`--dlltool`、`--linker` 和可选 `--linker-library-path`。X64 产物可通过同目录 `smoke_media.py` 准备 WinPE 测试光盘。该脚本使用相同工具参数、`--output` 与指向 x64 DLL 的 `--dll`。[工具路径示例](../print-mode-winpe/REPORT.md)

从项目根目录运行本机模型。SDD 原件继续留在已核验的本地提取目录。

```sh
scratch=$(mktemp -d /tmp/m1136-queue-check.XXXXXX)
cc -std=c11 -O2 -Wall -Wextra -Werror -I driver_reimplementation/native \
  test_print_queue_win32.c \
  driver_reimplementation/native/print_{queue_win32,packaging_win32,packaging,sdd,defaults,parameters,devparams,context,mode,ddi,document}.c \
  -o "$scratch/test"
"$scratch/test" extracted/catalog/English/PrntDriver/HPM1130SD.SDD
```
