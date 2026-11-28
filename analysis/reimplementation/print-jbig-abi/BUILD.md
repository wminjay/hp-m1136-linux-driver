# 有界 JBIG 流式接口的构建

这是 M1136 调用路径的部分 GC 接口实现，不是完整 HPM1210GC，也不是已注册的 Windows 打印驱动。源码及合成夹具包不含 HP DLL、预编译 PE、真实扫描件或设备数据。

生产源码为 `print_job.c`、`print_jbig_internal.h`、`print_jbig_abi.c/.h`、`print_jbig_win32.c` 及相应头文件/公开 QM 表。调用规则和范围见 `print_jbig_abi.h`：std-call 导出四个原名称，输出回调为 cdecl；只支持 DWORD 宽度的单平面两行路径，非零 TX 要求宽度至少160。其他 GC 范围尚未复刻。

解压源码/合成夹具包后，在解压根目录可编译运行：

```sh
cc -std=c11 -Wall -Wextra -Werror -O2 -fno-builtin -Idriver_reimplementation/native \
  driver_reimplementation/native/print_job.c driver_reimplementation/native/print_jbig_abi.c \
  test_print_jbig_cases.c test_print_jbig_memory.c test_print_jbig_native.c -o /tmp/m1136-jbig-test
/tmp/m1136-jbig-test fixtures/stream.bin
```

测试检查75个场景的完整回调数据、时机、参数及源缓冲区，并检查本机/Pi堆分配失败和保护区。夹具是此前原始指令观察生成的合成数据，不在解压构建中重新运行原 DLL。生命周期测试可将上述三个测试源码换为 `test_print_jbig_lifecycle.c`，运行生成程序而不传参数，检查双实例交错与回调内递归 Write/End。ASan/UBSan 构建将 `-O2` 换为 `-O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer`。

旧整作业回归使用 `test_print_job_cases.c test_print_job_native.c` 和 `fixtures/job.bin`。两类测试都不会打开打印机、修改系统配置或提交设备命令。

Windows 交叉构建：

```sh
python3 tools/build_print_job_win32.py --jbig-abi --arch x64 --output /tmp/m1136-jbig-win-new \
  --clang /absolute/path/clang --dlltool /absolute/path/llvm-dlltool \
  --linker /absolute/path/lld-link
```

输出目录须不存在；需要时传 `--linker-library-path`。`--arch x86` 可构建32位版；去掉 `--jbig-abi` 构建已有整作业 DLL/客户端。流式 DLL 只导出 `JBIG_End/Start/StartEx/Write`，序号155…158，只导入 KERNEL32 的堆接口，不能代替还需要大量图形/SDDM导出的完整 GC。客户端以绝对路径加载自身旁边的测试 DLL 并读取相邻 `cases.bin`。

原始观察的重新生成需要本地已校验 `extracted/drv32/HPM1210GC.dll`、venv中的 Unicorn/pefile 和先前公开参考源码：运行本目录 `generate.py --output NEW_DIRECTORY`。那是有界 CPU 指令观察；不是原厂 DLL 的 Windows 原生运行。已保留的窄宽度、三行和部分优化分支差异不能被夹具通过覆盖，详见 REPORT.md。
