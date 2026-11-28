# 部分 TWAIN x86/x64 源码与构建

本包是独立实现的部分 TWAIN 数据源，尚未在 Windows 执行或通过 DSM/真实扫描验收，不能替代完整 HP 驱动。两个架构分别构建，不能混用。没有原厂 DLL 或图像。

解压后在 `source` 目录执行，提供绝对工具路径；输出目录必须尚不存在：

```sh
python3 -B tools/build_twain_win32.py --arch x64 --client --output /absolute/path/unbound-x64 --clang /absolute/path/clang --dlltool /absolute/path/llvm-dlltool --linker /absolute/path/lld-link
python3 -B tools/build_capture_win32.py --arch x64 --output /absolute/path/bound-x64 --clang /absolute/path/clang --dlltool /absolute/path/llvm-dlltool --linker /absolute/path/lld-link
```

将 `x64` 改为 `x86` 可构建 32 位版本，省略 `--arch` 仍默认 x86。Homebrew lld 需要时另传 `--linker-library-path`。本轮使用 clang/llvm-dlltool 20.1.2、lld-link 23.1.6；具体参数和摘要见 evidence。x86 声明子系统版本 5.01，x64 为 6.00；x64 开启动态基址、高熵地址及栈展开表。构建不会执行 PE 或安装驱动。

`windows/<arch>/test-twain-<arch>.exe` 是仅针对同目录 `m1136_twain_partial.ds` 的直接导出入口测试程序，不使用 DSM，也不连接采集后端。未绑定源在 EnableDS 返回 NODS，不能产生图像。测试程序本轮只交叉编译，未运行。

`m1136_twain_capture_partial.ds` 连接设备发现、USBSCAN 与本项目采集核心。它的 EnableDS 可以启动真实扫描；SETUPFILEXFER/SET 可以创建或截断文件，GET/GETDEFAULT 可以创建临时空文件。不要把它替换到未绑定测试程序旁冒充已验证实现。没有注册/安装脚本，设备选择、Windows 服务协作和 DSM 集成仍需验证。

绑定源现支持受预算约束的 Gray8/RGB24、75/100/150/200/300/600/1200dpi、平板区域、NATIVE/FILE/MEMORY 三种输出及 16 项能力子集。FILE 固定输出未压缩 BMP24，保留此前记录的文件设置副作用。整页预算、同步采集时机、并发、BW1、完整插值/颜色/SDK/UI/安装功能仍有限制，详见本轮报告与以前 TWAIN 文件阶段报告。

在 macOS/Linux 安装已有 C 编译器、Python3 和 Pillow 后，可运行纯合成回归：

```sh
python3 -B -m unittest -v test_twain_core test_twain_scan_settings test_twain_native test_twain_file test_capture_win32 test_twain_bmp_reference test_twain_dib_reference test_twain_settings_reference
```

优化和 ASan/UBSan 检查不调用真实 Windows API；合成系统句柄在 64 位主机保留非零高 32 位。192 例 BMP 和 192 例 DIB 由 Pillow 独立解码。Pi 的 ARMv6/32 位回归只证明共享 C 代码可移植性，不能证明 Windows x64 ABI 或硬件路径。

本项目 C 实现按源码标注为 GPL-2.0-or-later，完整 GPL 文本附于 `source/GPL-2.0.txt`；独立于 HP 运行时不等于 clean-room。官方头文件对照使用 TWAIN Working Group 的 TWAIN 1.9 头，摘要和来源在 evidence/header-oracle.json；该参考头不包含在本交付包内。
