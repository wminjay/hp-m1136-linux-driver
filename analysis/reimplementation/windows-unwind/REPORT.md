# WIA 与已有端口采集的 x64 栈展开修复

已修复 WIA COM、独立属性辅助库、已有端口采集库及其客户端的64位构建：现在显式生成 Windows x64 栈展开信息。三个构建器的 x86 分支和六个 x86 产物保持修改前当前基线不变；所有 C、头文件、资源和客户端源码未改。**本轮没有执行 Windows PE、调用 Windows 展开接口或真实设备；完整驱动未完成。**

## 问题与修复

此前 WIA COM x64 DLL 70,656字节，SHA256 `bd618a388ac739373c507da5fc79a54d8c25aa336acf27c5dd5eb5acfbe414c4`，其客户端5,632字节；两者展开表为空。新的[预改动构建基线](baseline-builds.json)确认，独立属性库和已有端口采集库及其客户端也有同样缺口，六个 x64 PE 都没有展开记录。

三个构建器都使用 `-ffreestanding`。[Clang 文档](https://clang.llvm.org/docs/UsersManual.html#freestanding-builds)说明该参数默认关闭展开表；[Microsoft x64 展开约定](https://learn.microsoft.com/en-us/cpp/build/exception-handling-x64)要求为分配栈空间、调用其他函数等非叶函数提供表项。构建成功本身不能证明这项 ABI 要求成立。

[`build_wia_com_win32.py`](../../../tools/build_wia_com_win32.py)、[`build_wia_properties_win32.py`](../../../tools/build_wia_properties_win32.py)和[`build_scan_port_win32.py`](../../../tools/build_scan_port_win32.py)已在 x64 分支、`-ffreestanding` 之后加入 `-fasynchronous-unwind-tables`。没有增加 CRT、原厂库或注册/安装操作。此前 TWAIN 的两个构建器已单独完成此修复；[当前构建器覆盖记录](builder-coverage.json)确认工作树五个支持 x64 的构建器，其43个实际 x64 C 编译命令均显式开启展开表。

## 静态验证

[本轮审计](audit-result.json)核对十二个 PE 的机器类型、导出/序号与入口RVA、系统导入、动态基址/NX、高熵标记、TLS/延迟导入、节权限、资源身份与内容。对应导出、系统导入和资源负载与基线一致；六个 x86 PE 逐字节一致。增加 xdata 可能移动资源节，资源核对按树路径、代码页及负载摘要进行，不要求目录中的 RVA 字节相同。

| x64 产物 | 当前字节 | 展开表项 | 已检查目标 | 表覆盖 / 叶函数或尾跳转 |
| --- | ---: | ---: | ---: | ---: |
| WIA COM DLL | 74240 | 140 | 87 | 54 / 33 |
| WIA COM 客户端 | 6144 | 1 | 1 | 1 / 0 |
| 属性辅助 DLL | 7680 | 12 | 18 | 7 / 11 |
| 属性客户端 | 3072 | 1 | 1 | 1 / 0 |
| 已有端口采集 DLL | 18944 | 21 | 2 | 2 / 0 |
| 已有端口客户端 | 2560 | 1 | 1 | 1 / 0 |

总计176条展开记录、110个目标，66个由表覆盖，44个为无需表的叶函数或尾跳转包装器。审计遍历导出、进程入口及 DIR64 重定位数据中指向代码节的指针，再跟进直接尾跳转目标，覆盖 COM 虚表和静态回调表中的相关目标。表记录核对版本1、flags0、顺序/范围、序言长度以及代码/只读展开信息节。

对于没有表的目标，[审计代码](audit.py)用 Capstone 静态解码有界控制流，检查所有所见分支不修改 RSP 或非易失寄存器、不执行 CALL，并以 RET 或尾跳转结束；直接外部尾跳转目标继续核对。记录保留实际指令字节。该检查只适用于这些产物，不是通用 PE 验证器，也没有证明 Windows RtlVirtualUnwind 的实际行为、所有内部函数路径或异常时资源释放正确。各 x64 构建目录同时保留 LLVM `--unwind` 输出。

## 源码交付与回归

[部分源码与产物包](m1136-wia-port-unwind-partial.zip)89个文件，含68份source材料和12个PE；255087字节，SHA256 `4443462164c9dbf513ca74a0e41a447c115dd8e088b13ddd2fea98cc11313cb9`。[仅包内源码复建](source-only-rebuild/result.json)提取source材料后，三种模块/客户端、两种架构全部重建，12个PE逐字节一致，没有依赖原厂材料或执行PE。

同一提取目录的八项优化/ASan+UBSan检查通过：WIA COM、采集/流输出、已有端口、写属性和删除动作，使用合成 API、资源与像素。它们验证源码包闭合及既有可移植逻辑，没有产生 Windows、真实文件删除或图像证据。[使用说明](BUILD.md)区分三个模块与客户端，并保留真实采集/文件入口和未安装状态的边界。

[修改前172份输入](before-source-pins.json)、[源码摘要](source-pins.json)、[三份构建器与四份文档差异](existing-source-changes.diff)、[当前全局清单](current-source-pins.json)及[最终核验](final-check.json)保留版本关系。共享源码未改，因此沿用已核对来源的此前 Pi 模型证据；本轮没有新的 Pi 操作，也未将 ARM 测试当成 Windows x64 运行证明。

WIA 的格式/RAW扩展名差异、完整模式、线程及服务生命周期、设备争用和错误恢复仍开放；真实扫描图像、Windows/DSM/WIA服务运行、SDK算法、界面与安装卸载仍需完成。本轮不关闭 U01/S04/S07 或完整范围，也不修改以前阶段的历史构建、ZIP和摘要。
