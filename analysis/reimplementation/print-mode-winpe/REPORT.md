# SU 打印模式包装在 WinPE x64 实际通过

隔离测试机 M1136 Driver Lab Fresh x64 在微软 WinPE 10.0.19041.1288 启动测试程序，控制台显示 `PACKAGING_EXIT=0`。测试使用已封存的 SU/GC/SD 参考夹具和同一套独立 C 测试。480 组事件包括 475 组原版正常返回和 5 组原版除零。一致性检查覆盖全部正常返回，后 5 组验证独立实现返回失败并释放临时区。

| 检查 | WinPE x64 结果 |
|---|---:|
| SU 前置事件 | 480 |
| 后置释放事件 | 495 |
| A/W 转换 | 240 |
| 完整 W 模式进入生产解析器并匹配 PDEV 能力字段 | 160 |
| 生产 PDEV 解析器按几何或容量限制拒绝 | 5 |
| 公开尺寸为零的转换契约 | 2 |
| 输入长度或输出容量边界 | 2016 |

Windows 运行程序链接原样的打包、模式校验、GC 上下文、SD 参数、PDEV 和文档核心，调用与本机/Pi 相同的测试函数。配置、DocumentProperties、CP1252 转换以及打印模式所有权回调均由合成服务提供。可执行文件仅导入 WinPE 的 msvcrt 和 ntdll。阶段新增的是测试入口与构建工具。Win32 打印驱动入口、完整代码页及配置服务、x86 执行、原版渲染、spooler 和安装验收仍开放。

结果从测试机控制台逐项转录，与已封存的本机优化、sanitizer 和 Pi O0/O2 快照一致。原始来宾日志留在 `X:\m1136-mode-winpe-01` 的 RAM 盘。测试只读光盘含独立 EXE、合成夹具和批处理。退出后已关闭测试终端并恢复原安装光盘。Windows 安装许可框仍未勾选，旧测试机仍处于暂停状态。[运行记录](windows-observation.json)

## 构建与复现

从项目根目录运行。使用新的输出目录。若本机 Clang 或 LLD 路径不同，传入本机路径。Homebrew LLD 需要额外动态库路径时，通过 `--linker-library-path` 仅为链接步骤设置。

```sh
.venv/bin/python analysis/reimplementation/print-mode-winpe/build.py \
  --output /tmp/m1136-mode-winpe-rebuild \
  --clang /opt/homebrew/Cellar/llvm/20.1.2/bin/clang \
  --dlltool /opt/homebrew/Cellar/llvm/20.1.2/bin/llvm-dlltool \
  --linker /opt/homebrew/Cellar/lld/23.1.6/bin/lld-link \
  --linker-library-path /opt/homebrew/Cellar/lld/23.1.6/lib:/opt/homebrew/Cellar/llvm/23.1.6/lib:/opt/homebrew/Cellar/z3/5.4.1/lib:/opt/homebrew/Cellar/xz/5.8.4/lib:/opt/homebrew/Cellar/lz4/1.11.1/lib
```

在隔离 WinPE x64 来宾挂载输出的 `mode-test.iso`，从该光盘执行 `go.cmd`。同一 WinPE 会话中如已有阶段 RAM 日志目录，脚本会拒绝重复使用。正式运行的 `build-03` 与独立目录重建 `build-04` 的三个介质文件逐字节一致。构建输出与光盘留在本地。SU 打包实现及其原版对照保存在提交 `2263aef`，本阶段以该封存源码和夹具为基线。[SU 包装报告](../print-mode-packaging/REPORT.md)
