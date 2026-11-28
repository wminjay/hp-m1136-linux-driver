# 原生单色打印核心的构建

这是可链接的 C 核心及合成测试，尚未实现 Windows 打印渲染 DDI，不注册或发送打印作业。

生产源码为 `driver_reimplementation/native/print_job.c`、`print_job.h`、`print_job_tables.h`。使用 C11，接口为默认 cdecl；不分配内存、不执行 I/O，也不依赖 Python、CRT、JBIG 动态库或设备。调用者按 `pj_workspace()` 的返回值提供独立缓冲区；头文件说明像素格式、参数和所有权。

从项目根目录或源码包解压根目录执行：

```sh
python3 -s -E -B test_print_job_native.py --output /tmp/m1136-print-new-run
```

输出目录必须尚不存在。需要 Python 3.9+ 和支持 AddressSanitizer/UBSan 的本机 C 编译器。工具重新编译包内公开 JBIG 参考、生成合成输入与期望字节，再编译和运行优化/消毒器版 C 核心。`cases.bin` 可供 ARM 或 Windows 客户端使用；不会提交给打印机。参考源码保留此前已披露的两处 y-2 边界修正，详见 `analysis/reimplementation/print-atmove/REPORT.md`，不是宣称未经修改的上游在所有输入上都正确。

Windows 交叉构建需显式指定三个绝对工具路径，例：

```sh
python3 tools/build_print_job_win32.py --arch x64 --output /tmp/m1136-print-win-new \
  --clang /absolute/path/clang --dlltool /absolute/path/llvm-dlltool \
  --linker /absolute/path/lld-link
```

架构可改为 `x86`；动态链接器若需要库路径，传 `--linker-library-path`。生成 `m1136_print_job.dll` 和 `m1136_print_job_test.exe`。核心导出三个 `pj_*` API，没有导入；测试客户端仅导入 KERNEL32，读取与自身相邻的 `cases.bin`，通过绝对路径加载相邻核心。它比较全部期望字节，检查输入/输出保护区与失败原子性；不会调用 spooler、USB 或注册表。

本阶段的 x64 WinPE 实际运行记录与 x86 交叉构建证据分开保留。构建成功不能替代 x86 原生运行、完整 Windows、打印 DDI、真实设备和纸面验收。源自公开 JBIG/HPLIP 路径的 GPL 适配不是 clean-room，也尚未证明与原厂 Windows 自适应或半色调策略等价。
