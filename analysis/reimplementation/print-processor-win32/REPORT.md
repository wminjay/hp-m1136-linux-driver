# Windows RAW 和 IMF 打印处理器

基线提交 `56df68f`。新增独立 `m1136_print_processor.dll`，实现 Windows SDK 的六个打印处理器入口。原 HPM1210PP x86 和 x64 导出及 x86 数据类型表用于定位入口。原表在 `0x1000ecd0` 列出 RAW、IMF。原处理器 Open 阶段保存作业信息，Print 通过 spooler 分别取得作业读取句柄和端口写入句柄。原 IMF 路径动态取得 GC 的 ImfStartDoc、ImfWritePrinter、ImfEndDoc。原 GC x86 的 WritePrinter 导出 RVA `0x8b610` 在标准 spool 分支调用 WINSPOOL.DRV 的 WritePrinter。独立路径按 SDK 和标准 spool 路由接线。[Windows 打印处理器入口](https://learn.microsoft.com/en-us/windows-hardware/drivers/print/functions-defined-by-print-processors) [Windows RAW 输出接口](https://learn.microsoft.com/en-us/windows-hardware/drivers/print/processing-a-print-job) [ReadPrinter 作业命名](https://learn.microsoft.com/en-us/windows/win32/printdocs/readprinter) [ReactOS 公开端口和作业句柄样例](https://github.com/reactos/reactos/blob/master/win32ss/printing/processors/winprint/raw.c)

IMF 从 `Printer, Job N` 句柄以最多 64 KiB 分块读入现有 ZIMF 解码器，复用每页模式和纯黑白整页位图转换。收齐并核对结束记录后，才打开 `..., Port` 句柄，按 RAW 启动作业和写入 PJL/ZJS。RAW 字节原样转发，带 ZIMF 文件头却标为 RAW 的数据会在端口打开前拒绝。支持推进已确认的短写，零进展和写失败终止作业。暂停、恢复和取消通过 SRW 锁及条件变量协调，活动句柄由锁保护。已经开始的输出失败时尝试 AbortPrinter，保留主错误并关闭源和端口句柄。同一处理器句柄只执行一次作业。阻塞中的系统 I/O 或压缩调用结算后才能继续处理控制请求，已被端口接受的字节无法撤回。

用 `--independent-imf` 构建的打印 DDI 在 StartDoc 检查队列的处理器为 `M1136Imf`、数据类型为 IMF，且 RawMode 关闭或未设置。该构建从标准 WINSPOOL.DRV 输出 ZIMF。旧构建仍用于原 GC 路由对照。队列注册、驱动安装、真实 Windows spooler、GDI 应用及物理输出仍待验收。IMF 转换的灰阶、原半色调和额外绘图记录仍开放。

## 证据

- 本机 O2、ASan/UBSan 验证 14 个 RAW 和 IMF 作业、5 个 DDI 路由场景。采用生产序列化器生成两页 IMF，经 Win32 入口和合成 spooler 服务产出与直接编码一致的 2659 字节。覆盖分块、短写、误标或截断输入、源读取失败、内存分配失败、暂停后恢复或取消、写出中取消、失败后的句柄清理和错误保留。
- Pi ARMv6 ELF32 的 O0、O2 在普通用户目录运行同一模型并通过。模型使用合成 Windows API，不调用 Pi 的 USB 或打印服务。
- x86/x64 分别通过 15 项 SDK 结构布局断言，处理器和独立 DDI 交叉链接并复核 PE 导入/导出。处理器导入 KERNEL32 和 SPOOLSS，独立 DDI 导入 KERNEL32、GDI32 和 WINSPOOL。两种架构的传统 DDI 另成功交叉链接。
- 从 Windows 10 Enterprise LTSC 评估安装镜像读取并静态核对 x64 SPOOLSS 的全部七个所需导出以及 x86/x64 WINSPOOL 的三个所需导出。该安装镜像没有提供可供本次核对的原生 x86 SPOOLSS。WinPE 的 boot.wim 含 WINSPOOL，缺 SPOOLSS。系统镜像导出查询未启动服务。
- 原 HPM1210PP x86 SHA256 为 `d42a572d17040220f0727504abda6786519e6d581bc6a8e79d729043f60aacc6`，x64 为 `eef0a91aabc76803f0ea620b7a13ce7a91d0acc47d575e8b9c1a520eb25e9355`。本阶段的路线观察以原 PE 与静态分析为依据。

## 重建

本机使用两个可选测试开关联合验证。改为 `-O1 -g -fsanitize=address,undefined` 可重跑消毒器版。

```sh
stage=$(mktemp -d /tmp/m1136-processor.XXXXXX)
cc -DTEST_PRINT_PROCESSOR -DPD_INDEPENDENT_IMF -std=c11 -Wall -Wextra -Werror -O2 \
  -I driver_reimplementation/native test_print_zimf_job.c test_print_processor_win32.c \
  driver_reimplementation/native/print_processor_win32.c driver_reimplementation/native/print_ddi_win32.c \
  driver_reimplementation/native/print_document.c driver_reimplementation/native/print_job.c \
  driver_reimplementation/native/print_zimf.c driver_reimplementation/native/print_zimf_job.c \
  -o "$stage/test"
"$stage/test"
```

`tools/build_print_processor_win32.py` 支持 `--arch x86` 和 `--arch x64`，Windows 工具参数与现有 `tools/build_print_ddi_win32.py` 相同。另给后者传入 `--independent-imf` 构建独立 DDI。注册名为 `M1136Imf` 的处理器及默认数据类型为 IMF 的测试队列属于 Windows 实际安装验收。
