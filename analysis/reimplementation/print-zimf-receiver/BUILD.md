# 重建独立 ZIMF 接收组件

当前生产组件为 `print_zimf.c/.h`；Windows DLL另链接 `print_zimf_memory.c` 的无CRT复制助手。测试使用既有生产 `print_document.c`，没有修改旧生产实现。

```sh
.venv/bin/python analysis/reimplementation/print-zimf-receiver/original_receiver.py --output /tmp/m1136-zimf-original-new
.venv/bin/python analysis/reimplementation/print-zimf-receiver/validate.py --output /tmp/m1136-zimf-host-new
python3 tools/validate_print_zimf_pi.py --output /tmp/m1136-zimf-pi-new --fixture analysis/reimplementation/print-zimf-receiver/original-01/cases.bin
```

原观察需要本地已有GC32及Python pefile/unicorn；渲染分派/Heap明确为替身。主机/Pi测试只需要自己的C源码与已纳入Git的合成夹具。所有工具创建新输出目录，拒绝覆盖旧结果。正式结果为 `host-01` 和 `pi-01`。

```sh
python3 tools/build_print_zimf_win32.py --arch x64 --output /tmp/m1136-zimf-x64-new --clang /opt/homebrew/Cellar/llvm/20.1.2/bin/clang --dlltool /opt/homebrew/Cellar/llvm/20.1.2/bin/llvm-dlltool --linker /opt/homebrew/Cellar/lld/23.1.6/bin/lld-link --linker-library-path /opt/homebrew/Cellar/lld/23.1.6/lib:/opt/homebrew/Cellar/llvm/23.1.6/lib:/opt/homebrew/Cellar/z3/5.4.1/lib:/opt/homebrew/Cellar/xz/5.8.4/lib:/opt/homebrew/Cellar/lz4/1.11.1/lib
```

x86更改arch及目录即可。自有API为cdecl，def中使用公开名字，不能再给LLD重复添加下划线。正式构建为 `x64-final` 和 `x86-final-02`。Windows客户端实际装载接收DLL，生产文档核心静态链接在客户端；不调用原厂模块、spooler或设备。

`package.py`接受output及相同四项工具参数，打包源码/许可证/合成夹具并在隔离目录重建4个PE；`delivery-02`通过。包内README说明无需原厂库的独立模型编译命令。`make_media.py --build`只创建一次 `windows-01`，ISO只有自身DLL/EXE、cases.bin和go.cmd；不含HP DLL或SDK/VM。测试脚本写 `X:\m1136-zimf-01` RAM目录，该目录存在即拒绝重复运行。后续运行需要新修订，保留旧媒体/日志。

```sh
.venv/bin/python analysis/reimplementation/print-zimf-receiver/audit.py --preflight
```

提交后使用 `--seal`建立一次本地源码/证据封存，无参数复核。审计将检查旧667份证据、2145份基线源码及本阶段明确改动，不关闭整个驱动目标。Windows人工转录的范围和未验证项见REPORT。
