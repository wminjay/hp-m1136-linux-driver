# 重建 AirSane lineart9

[重建脚本](../../../tools/rebuild_m1136_airsane.sh)校验 AirSane v0.4.16 上游归档及 lineart9 的九个补丁，然后在临时目录解包和构建。脚本使用 GNU/Linux 工具、CMake、GCC 或支持 `-ffile-prefix-map` 的 Clang，以及 SANE、Avahi、libusb、JPEG、PNG 和 libxml2 开发包。Bookworm 的 `libxml2-dev` 依赖 `libicu-dev`。Debian 包模式另需 `dpkg-dev` 和原生 ARMv6 armhf 环境。

独立源码归档包含上游原件、九个补丁、两份构建脚本、许可和使用说明。两次装配的字节一致，另在空目录解包复核 14 项校验。归档 SHA-256 为 `3f2eabe3e722129551208f195247e58c94b675b373dfdaa2d9ce356ff0a76eec`。[下载源码归档](../../../toolchain/windows-driver-lab/pi-lineart9-portable.LgFWSK/m1136-airsane-lineart9-source.tar.gz) · [解包回执](../../../toolchain/windows-driver-lab/pi-lineart9-portable.LgFWSK/source-readback.txt)

将 `upstream` 设为已固定的 `AirSane-v0.4.16.tar.gz` 路径。上游归档的 SHA-256 为 `0cc662c39978daefa8cfcaa6627054afcb17de166614a0119be4230ad10f1f86`。运行时使用现有目录内的新输出文件名。默认单路编译。可用 `CMAKE_BUILD_PARALLEL_LEVEL` 设定并行度。

```sh
tools/rebuild_m1136_airsane.sh --binary "$upstream" "$PWD/airsaned"
tools/rebuild_m1136_airsane.sh --deb "$upstream"     "$PWD/m1136-independent-airsane-lineart_0.4.16+lineart9_armhf.deb"
```

若使用提前解包的 Debian 开发文件，可在输出路径后传入 `-DLIBXML2_INCLUDE_DIR=…` 和 `-DLIBXML2_LIBRARY=…`。独立服务在运行时仍使用平台的标准共享库和原有的 `m1136-independent` 伴侣包依赖。历史 ARMv6 二进制包随附的[二段式打包脚本](../../../tools/build_m1136_airsane_deb.sh)从已构建的 ELF 生成包，保留包名、版本、最低驱动版本、`dpkg-shlibdeps` 依赖解析、安装路径和 root 所有权。新的源码重建入口复用该脚本。已验收的历史安装包和它携带的脚本可继续用于原始产物审计。[lineart9 功能验收与已验收安装包](TONE.md)

若 `libicu-dev` 同样是解包到独立目录的文件，将其 `usr/include` 加入 `CPLUS_INCLUDE_PATH`，使编译器能找到 `unicode/ucnv.h`。Pi 首次尝试在缺少这一路径时停止。加入路径后先用 C++ 语法检查验证 `libxml/encoding.h` 可完整引用，再启动源代码构建。[Pi 首次尝试](../../../toolchain/windows-driver-lab/pi-lineart9-portable.LgFWSK/pi-portable-first-build.txt) · [补齐头文件路径后的构建](../../../toolchain/windows-driver-lab/pi-lineart9-portable.LgFWSK/pi-portable-first-build-retry.txt)

构建使用归档根目录的 UTC 时间 `2026-11-02T11:59:03Z`，即 `SOURCE_DATE_EPOCH=1793620743`。该值固定 CMake 的版本时间，以及 Debian ar 容器时间和新生成文件的 tar 时间。临时编译路径映射到 `/usr/src/m1136-airsane`，上游版本探测不会读取外层 Git 工作区，构建也不会把临时库搜索路径写入 ELF。包的控制和数据归档都使用 gzip 级别 9。字节级比对要求同一架构、工具链、开发包和构建选项，打包主机时钟须晚于归档日期。新的时间和路径规则会产生自己的摘要，历史安装包继续按原摘要核验。[CMake 时间规则](https://cmake.org/cmake/help/v3.25/command/string.html#timestamp) · [Debian 打包环境](https://manpages.debian.org/bookworm/dpkg/dpkg-deb.1.en.html#ENVIRONMENT)

## 两个路径的离线比对

```sh
scratch=$(mktemp -d)
mkdir "$scratch/first" "$scratch/second prefix"
TMPDIR="$scratch/first" tools/rebuild_m1136_airsane.sh --binary "$upstream" "$scratch/first/airsaned"
TMPDIR="$scratch/second prefix" tools/rebuild_m1136_airsane.sh --binary "$upstream" "$scratch/second prefix/airsaned"
cmp "$scratch/first/airsaned" "$scratch/second prefix/airsaned"
```

在禁用网络且没有打印机设备挂载的 Debian Bookworm ARM64 容器中，GCC 12.2.0、CMake 3.25.1 和同一套开发包进行了两次独立构建。测试分别采用四路和两路编译。第二个临时路径含空格，位于另一 Git 仓库内，并注入了该仓库的 Git 环境变量和不同的构建时间环境变量。两个 AArch64 ELF 完全一致，SHA-256 为 `2a37f6ad6523a4395a88a7f505a49fdf0d477af82870ff39bec6873e724d426a`。ELF 字符串核对了 UTC 时间和映射路径，两条临时路径均未出现在 ELF。ARM64 上尝试生成 `--deb` 被拒绝。重复使用已有输出文件名也被拒绝。

在同一容器中，把已验收的 ARMhf 安装包解开到两个不同目录，为两份副本分别设置不同的文件时间，再用同一个固定时间、gzip 级别和 root 所有权选项重封。两份输出逐字节一致，SHA-256 为 `7c6779e2a1a64d1ebb29f7aa5c13f0db65b85cb0c909229ac63c116481b15b65`。检查了包名、版本、架构、依赖字段和 `md5sums`，并核对 ar 时间和 gzip 头。这项检查使用已验收的 ARMhf 文件树，验证归档序列化。完整源码重建另在原生 Pi 完成。

第三次源码构建得到相同 ELF 摘要，并通过 Bookworm 的真实 `scanimage -d escl:…` 夹具。六次网络扫描逐字节匹配预期，十二次成功调用的采集参数与原始像素摘要均一致，九种无效票据均在启动工作进程前失败。[eSCL 验收脚本](verify_escl_tone.py)

## Pi 原生可复现包

在 Pi 上用固定归档、九份补丁和已解包的 libxml2／ICU 头文件，分别从两个临时目录完成 ARMv6 源码至 Debian 包的构建。首个目录含空格，第二个目录路径不同。两份 ELF SHA-256 均为 `f418a5143d66b321c9cd9b84e17a85272bbd9935048e52a1b8a795df9aafb53c`，两份 Debian 包均为 `54fe78c5e3bc1c2ff19e7a788f910b9d0504206c5cd54603b97beb55008ee0c4`，整包逐字节比较通过。ELF 核对了 ARMv6 硬浮点、固定源码前缀和动态链接，USB 缓存计数为 86。[首个 Pi 源码构建](../../../toolchain/windows-driver-lab/pi-lineart9-portable.LgFWSK/pi-portable-first-build-retry.txt) · [第二个 Pi 构建与整包对比](../../../toolchain/windows-driver-lab/pi-lineart9-portable.LgFWSK/pi-portable-second-build.txt)

首包的控制字段与已验收的 lineart9 一致。直接解包验证 ELF 动态链接，并在隔离网络和 USB 节点的命名空间运行 Pi 的实际 `scanimage`。六个 eSCL 色调结果各与 16,875 字节参考匹配，12 个采集进程输入摘要均一致，九种无效票据均在采集前拒绝。测试前后实体 USB 缓存计数为 86。[Pi 新包色调回归](../../../toolchain/windows-driver-lab/pi-lineart9-portable.LgFWSK/pi-portable-packaged-tone.txt)

从 Pi 回读首包并核对全部 15 个安装文件及其 `md5sums`。与历史包比较，内容差异仅为 ELF 本身及更新它的校验表，控制字段、源码、补丁和文档文本一致。新的打包入口使用 `umask 022`，三个许可证或说明文件从旧包的 `0600` 变为 `0644`。新包的 ar 与 tar 时间均为 `1793620743`，所有归档项目仍归 root。[首个 ARMhf 可复现包](../../../toolchain/windows-driver-lab/pi-lineart9-portable.LgFWSK/armv6-portable-first/m1136-independent-airsane-lineart_0.4.16+lineart9_armhf.deb) · [逐文件和时间核验](../../../toolchain/windows-driver-lab/pi-lineart9-portable.LgFWSK/armv6-portable-first/package-readback-final.txt)

该包与常规 lab56 在 Pi 的隔离 dpkg 根通过成对升级、回退、再安装、依赖保护和卸载。生产队列摘要、服务进程、租约和 USB 缓存通过首尾比较。实体窗口仍使用其已固定的历史 lineart9 摘要。[可复现包的隔离安装回执](../../../toolchain/windows-driver-lab/pi-lineart9-portable.LgFWSK/pi-portable-isolated-lifecycle.txt)
