# M1136 Windows 10 驱动验收包

此包供隔离的 Windows 10 x86 和 x64 来宾使用。打印、WIA 和 EWS 驱动文件采用未签名候选。这些组件仍需在完整 Windows 上分别完成签名、安装、应用验收和回滚。

| 目录 | 内容 |
| --- | --- |
| `print/` | 打印 0.1.1.1、成员清单和对应源码。源码 ZIP 内的 `analysis/reimplementation/print-installation/SOURCE.md` 提供构建说明。 |
| `wia/` | WIA 0.2.0.10 微型驱动、滤镜、INF 和对应源码。源码 ZIP 内的 `analysis/reimplementation/wia-installation/SOURCE.md` 提供构建说明。 |
| `twain/` | 两种架构的数据源、应用探针、安装与移除脚本，以及对应源码。运行需要同架构的 TWAIN DSM 和可用的 USBSCAN 绑定。 |
| `ews/` | Windows 10 x86/x64 的 KMDF EWS 候选和 MIT 许可源码。构建说明随源码 ZIP 提供。 |

打印、WIA 和 TWAIN 的对应源码附带 GPL 版本 2 文本及源码许可声明。构建使用的外部工具和运行时系统组件按其各自许可取得。

同一 Windows 来宾应使用本包配套的 WIA 与 TWAIN，新版共享扫描占用保护。

从项目源码根目录运行 `python3 tools/package_windows_candidates.py verify /path/to/m1136-windows-10-evaluation.zip` 可核对归档清单、预先确认的候选摘要和所有成员字节。
