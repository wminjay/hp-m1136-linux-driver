# TWAIN 数据源与 DSM 验收

Windows 验收 ZIP 包含本项目绑定 USBSCAN 的 x86 和 x64 数据源、两份应用端 DSM 探针、安装与移除脚本及对应源码。验收机需要相应架构的 TWAIN DSM 和适合的扫描设备驱动。安装脚本只放置本项目的 `.ds` 文件。

在隔离测试来宾内解包，使用管理员 Windows PowerShell 运行 `install_twain_source.ps1 -Action Install -Architecture x64`。32 位应用使用 `x86`。脚本核对并放置同架构数据源，路径为 Windows 的 `twain_64` 或 `twain_32` 下的 `m1136-independent`。随后在来宾控制台运行该架构目录下的 `m1136-twain-dsm-probe.exe`。探针通过系统 DSM 枚举，读取一次当前 `CAP_XFERCOUNT`，关闭源和 DSM。结束后用同一脚本及架构调用 `-Action Remove`，移除与清单完全一致的验收数据源。

探针不开启传输。运行实际 TWAIN 应用的扫描操作仍须完成 Windows 设备和 USBSCAN 验收，并使用已确认的非敏感原稿。

解包后可在 `source` 重建。使用 `python3 -m tools.build_capture_win32 --arch x86` 和 `--arch x64` 分别生成绑定数据源。两个命令都需指定绝对路径的 `--clang`、`--dlltool`、`--linker` 及新 `--output`。随后在同一目录用 `python3 -m tools.package_twain_dsm` 传入这三个工具、`--x86-build`、`--x64-build` 和新 `--output`。核验器使用 Python `pefile`。如果链接器需要额外的动态库路径，为两个构建入口设置 `--linker-library-path`。
