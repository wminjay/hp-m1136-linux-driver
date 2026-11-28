# Pending/RESET 源码增量构建

整个驱动未完成；本包是部分独立实现及合成测试。需要 Python3、C11 编译器、pthread；原版指令取证另需本地原材料、pefile 和 Unicorn，不包含在发行包中。

在源码根目录运行：

```sh
python3 -B -m unittest -v test_twain_pending_compat test_twain_core test_twain_pending test_twain_preview_core test_twain_async test_twain_live test_twain_stream_win32 test_twain_preview_transfer test_twain_setting_transitions
```

Windows交叉构建使用 `tools/build_twain_win32.py` 和 `tools/build_capture_win32.py`，分别指定 `--arch x86`、`--arch x64`、`--output`、`--clang`、`--dlltool`、`--linker`。私有前端另可加 `--client`。编译器需支持 MSVC target；macOS 的 lld 需要时另指定 `--linker-library-path`。当前机器的完整命令与工具路径保存在阶段 `windows-results.json` 和各构建目录的 `build-result.json`。

本轮包从独立目录重建六份 TWAIN PE 并运行153项隔离测试。包内不含原厂二进制、预编译 PE、实际图像或设备凭据。合成Win32/API替身、CPU/组件观察和Pi portable运行均不能代替 Windows 原生与真实扫描验收。
