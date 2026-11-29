# TWAIN 数据源与 DSM 验收

Windows 验收 ZIP 包含本项目绑定 USBSCAN 的 x86 和 x64 数据源、两份应用端 DSM 探针、安装与移除脚本及对应源码。验收机需要相应架构的 TWAIN DSM 和适合的扫描设备驱动。安装脚本只放置本项目的 `.ds` 文件。

在隔离测试来宾内解包，使用管理员 Windows PowerShell 运行 `install_twain_source.ps1 -Action Install -Architecture x64`。32 位应用使用 `x86`。脚本核对并放置同架构数据源，路径为 Windows 的 `twain_64` 或 `twain_32` 下的 `m1136-independent`。随后在来宾控制台运行该架构目录下的 `m1136-twain-dsm-probe.exe`。探针通过系统 DSM 枚举，读取一次当前 `CAP_XFERCOUNT`，关闭源和 DSM。结束后用同一脚本及架构调用 `-Action Remove`，移除与清单完全一致的验收数据源。

默认只枚举数据源。使用已确认的非敏感测试页后，可在调用探针前设置 `M1136_TWAIN_CAPTURE_PATH` 为新的 BMP 文件绝对路径。该模式只传输一次原生 RGB 图像。它通过 DSM 等待就绪，再获取 DIB、结束传输并关闭数据源。完整验收介质提供单页采集开关及回执。实际采集仍须在连接 USBSCAN 的 Windows 来宾验收。[TWAIN 2.4 规范](https://www.twain.org/wp-content/uploads/2017/03/TWAIN-2.4-Specification.pdf)

解包后可在 `source` 重建。使用 `python3 -m tools.build_capture_win32 --arch x86` 和 `--arch x64` 分别生成绑定数据源。两个命令都需指定绝对路径的 `--clang`、`--dlltool`、`--linker` 及新 `--output`。随后在同一目录用 `python3 -m tools.package_twain_dsm` 传入这三个工具、`--x86-build`、`--x64-build` 和新 `--output`。核验器使用 Python `pefile`。如果链接器需要额外的动态库路径，为两个构建入口设置 `--linker-library-path`。
