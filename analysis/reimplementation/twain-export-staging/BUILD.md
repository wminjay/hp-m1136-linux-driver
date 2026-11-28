# INFO、参数验证与导出暂存源码增量

整个驱动仍未完成。本包包含独立部分实现、合成测试及参考数据；没有商业二进制、预编译PE或真实图像。需要Python3、C11编译器及pthread。原版指令取证需要本地原材料、pefile和Unicorn，未包含在包中。

```sh
python3 -B -m unittest -v test_twain_export_staging test_twain_preview_core test_twain_preview_transfer test_twain_setting_transitions test_twain_pending_compat
```

Windows交叉构建使用 `tools/build_twain_win32.py`（私有前端，可加 `--client`）及 `tools/build_capture_win32.py`（绑定前端），指定 `--arch x86` 或 `--arch x64`、`--output`、`--clang`、`--dlltool`、`--linker`。macOS的lld需要时另指定 `--linker-library-path`。完整实用命令记录于阶段 `windows-results.json` 及构建目录 `build-result.json`。

源码包在独立目录重新构建六份TWAIN PE并运行155项隔离方法。交叉构建、原指令组件观察及Pi合成API运行不能代替Windows原生或真实扫描验收。完整SDK、空队列缓存、所有异常状态和整个驱动仍开放。
