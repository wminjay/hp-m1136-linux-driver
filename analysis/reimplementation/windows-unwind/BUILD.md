# WIA 与已有端口采集的部分 Windows 构建

本包包含 WIA COM、独立属性辅助库、已有端口采集库及各自直接调用客户端的 x86/x64 产物。它们尚未在 Windows 执行，也没有注册、安装或真实图像验收；不能替代完整 HP 驱动。

解压后在 `source` 目录构建，工具路径和输出路径须为绝对路径，输出目录须尚不存在：

```sh
python3 -B tools/build_wia_com_win32.py --arch x64 --output /absolute/path/com-x64 --clang /absolute/path/clang --dlltool /absolute/path/llvm-dlltool --linker /absolute/path/lld-link
python3 -B tools/build_wia_properties_win32.py --arch x64 --output /absolute/path/properties-x64 --clang /absolute/path/clang --dlltool /absolute/path/llvm-dlltool --linker /absolute/path/lld-link
python3 -B tools/build_scan_port_win32.py --arch x64 --output /absolute/path/port-x64 --clang /absolute/path/clang --dlltool /absolute/path/llvm-dlltool --linker /absolute/path/lld-link
```

COM 构建还需 `llvm-rc`，默认取 clang 同目录工具，可通过 `--resource-compiler` 指定。Homebrew lld 需要时传入 `--linker-library-path`。将 x64 改成 x86 构建对应架构；两种架构均声明子系统6.00。本轮工具为 clang/llvm-dlltool/llvm-rc 20.1.2、lld-link 23.1.6，完整命令及源码摘要在 evidence。构建不执行 PE 或安装驱动。

本轮仅为三个构建器的 x64 分支显式开启 `-fasynchronous-unwind-tables`；C/头文件/资源/客户端源码保持本轮基线不变，x86 六个 PE 逐字节不变。x64 三个库和三个客户端都有展开表。静态审计同时检查导出入口、进程入口以及重定位数据中的代码指针；无需表的短小叶函数和尾跳转包装器有单独的有界指令路径检查。这不等于已运行 Windows 异常处理或 RtlVirtualUnwind。

`windows/<arch>/com/test-wia-com.exe` 直接加载同目录 COM DLL，测试类工厂、接口及空上下文等逻辑，不注册组件。属性与已有端口探针在对应子目录；已有端口探针使用空参数拒绝路径。三个客户端都只编译未执行。系统仍需提供构建记录所列 WIASERVC、OLE 等 DLL，不能拿 Linux/Pi 执行结果作为 Windows ABI 证明。

COM DLL 包含能进入真实 USBSCAN、扫描采集、流输出和文件项删除的入口；这些能力须结合正确服务上下文和隔离测试环境验收。属性辅助库只提供独立校验入口；已有端口库要求借用已打开的端口和有效设置快照。包不提供硬件模拟替代真实扫描成功，也不提供安装/注册脚本。

现有共享核心、回调、流、借用端口和动作回归可在 macOS/Linux 上用已有 C 编译器与 Python3 执行：

```sh
python3 -B -m unittest -v test_wia_com test_wia_acquire test_scanner_capture_port test_wia_item_actions
```

这些检查使用合成 Win32/WIA API 和像素，包括优化与 ASan/UBSan 构建；没有 Windows、USB 或真实文件删除。RAW 流输出、格式枚举、扩展名差异、同步采集时机、并发及错误恢复等限制沿用项目 WIA 阶段报告，没有因增加展开表而获得新的功能验收。

本项目 C 实现按源码标注为 GPL-2.0-or-later，完整文本为 `source/GPL-2.0.txt`。本包不含原厂 DLL、原始设备图像或官方 SDK 头文件。
