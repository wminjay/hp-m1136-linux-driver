# Win32 CreateDC 和 ResetDC 的 SU 包装接线

`pm_win32_document_event` 将 Windows 的原生指针参数交给现有 `pm_event`。CreateDC 前置事件接受 `DOCEVENT_CREATEDCPRE` 的实际指针宽度，x86 为 16 字节，x64 为 32 字节。短 Create 记录走默认模式。ResetDC 前置事件和两个后置事件从输入槽读取 DEVMODEW 指针，前置成功才替换输出指针，后置释放时无需保留前置的配置对象。短指针槽在解引用之前拒绝。输入 DEVMODEW 的容量遵循 Windows 调用方提供完整缓冲区的约定。未支持事件保持原 SU 的零返回。[微软 DrvDocumentEvent 契约](https://learn.microsoft.com/windows-hardware/drivers/ddi/winddiui/nf-winddiui-drvdocumentevent) · [微软 CreateDC 结构说明](https://learn.microsoft.com/windows-hardware/drivers/ddi/winddiui/ns-winddiui-_docevent_createdcpre)

已对照本地 x86 SU 导出 RVA `0x458c0` 和 x64 RVA `0x66960` 的分支。独立适配要求 CreateDC 的保留指针为 NULL，并按完整指针宽度识别值为 2 的哨兵。原 x64 指令只比较低 32 位。尺寸静态断言由两种 COFF 目标实际编译验证。

ANSI/Wide 转换使用 Windows 当前 ACP，保留原 flags、终止符和 32 字符容量。传入 Windows API 前先在可用字节内确认终止符。ANSI 临时区使用带零初始化的 LocalAlloc，公开输出使用进程堆上的零初始化分配。POST 保留原版对 HeapFree 返回值的处理，调用方继续保有传入的指针值。

## 验证

- macOS 优化和 ASan+UBSan 通过新适配器测试。模拟 Windows API 检查原生参数、分配和释放顺序、失败重试、默认查询、哨兵与前置失败不写输出。已有 480 组原 SU/GC/SD 夹具在两种本机构建均重新通过。
- WinPE x64 10.0.19041.1288 实际返回 `EVENTS_EXIT=0`，观察到 ACP 1252，一次 CreateDC 和一次 ResetDC 前置成功，两次后置成功。测试实际调用 Windows 的 ACP、LocalAlloc 和进程堆接口，并核对含 U+00E9 的名称往返、DEVMODE 尺寸、私有长度及末尾标记。验证客户端用替身提供 `gm_confirm` 和 GC 上下文计算，完整计算仍由既有夹具提供对照。x86 仅生成对象。
- 控制台结果转录入记录，来宾日志留在 `X:\m1136-mode-events-01` RAM 目录。测试后恢复原安装光盘，许可框仍未勾选。[运行记录](windows-observation.json)

目前适配器接收调用方提供的每台打印机配置和默认值服务。下一步需要实现实际配置及默认值提供器，接入正式 `DrvDocumentEvent` 导出，再由 GDI/spooler 驱动调用并验证 PDEV 消费链。既有独立上下文数据仍含 32 位参考标记，原始 GC 对象 ABI 及安装验收继续开放。

## 重建

在项目根目录以新的输出路径运行。可使用上一阶段相同的 Clang、dlltool、LLD 和动态库路径。[工具路径示例](../print-mode-winpe/REPORT.md)

```sh
out=$(mktemp -d /tmp/m1136-event-host.XXXXXX)
cc -std=c11 -O2 -Wall -Wextra -Werror -I driver_reimplementation/native \
  test_print_packaging_win32.c driver_reimplementation/native/print_packaging.c \
  driver_reimplementation/native/print_packaging_win32.c -o "$out/test"
"$out/test"
```

`analysis/reimplementation/print-mode-win32/build.py` 接受 `--output`、`--clang`、`--dlltool`、`--linker` 和可选 `--linker-library-path`。挂载生成的 `events.iso`，在隔离 WinPE x64 中执行光盘根目录的 `go.cmd`。复用同一个来宾 RAM 会话时，脚本拒绝覆盖已有日志。本地产物、Windows 系统文件及原厂驱动均留在 Git 外。
