# M1136 AirSane 的 eSCL 亮度和对比度

候选补丁应用于 AirSane v0.4.16，位于 lineart8 的显式选区补丁之后。它只为 `m1136:flatbed` 上匹配独立驱动的固定点 SANE 百分比选项发布能力。Gray8 和 RGB8 的 eSCL 值为 0–2000，步进 1，出厂中性值 1000。换算到 SANE 的公式为 `(值 - 1000) / 10`。如果管理员设了静态默认值，`Normal` 取启动时的 SANE 读回值，并按驱动的十分之一百分点处理。省略一个字段时保留该字段的静态配置或 SANE 默认值。驱动的软件调整仍在原有位置应用，扫描工作进程的输入参数和原始像素保持原样。[SANE 对比度实现与证据](../linux-sane-backend/REPORT.md) · [候选补丁](tone-v0.4.16.patch)

eSCL 能力元素为 `scan:BrightnessSupport` 和 `scan:ContrastSupport`。请求可以使用对应的标准 `scan:Brightness` 和 `scan:Contrast`，也可以使用 SANE 自带网络后端发送的两个 `Support` 别名。解析检查命名空间和根的直接子元素。重复、非整数、超限和线稿调节均在启动工作进程前作为 `InvalidScanTicket` 处理。AirSane 的内部 Web 页面仍使用原来的内部表单解析。HTTP 201 的响应使用 `Location` 拼写，兼容 Bookworm 客户端的区分大小写查找。该客户端继续沿用它原有的 PDF 文档协商。另一个网络后端 `sane-airscan` 在客户端处理这两个选项。[OpenPrinting 能力定义](https://github.com/OpenPrinting/go-mfp/blob/master/proto/escl/scannercapabilities.go) · [OpenPrinting 票据定义](https://github.com/OpenPrinting/go-mfp/blob/master/proto/escl/scansettings.go) · [SANE 1.2.1 票据与 Location 处理](https://gitlab.com/sane-project/backends/-/raw/1.2.1/backend/escl/escl_newjob.c) · [sane-airscan 选项定义](https://github.com/alexpevzner/sane-airscan/blob/master/airscan-devops.c#L310)

## 重建和验证

[可复现重建入口](REPRODUCIBLE.md)校验上游归档及全部九个补丁，并固定时间、临时源码路径和打包压缩设置。不同构建目录下的三次 Bookworm ARM64 重建得到同一 ELF 摘要，其中一次也通过真实 `scanimage` 的 eSCL 亮度与对比度回归。该入口已在 Pi 的独立目录校验并暂存。[Pi 输入校验](../../../toolchain/windows-driver-lab/pi-lineart9-portable.LgFWSK/pi-input-check.txt)

在仓库根目录执行。设 `upstream` 为 AirSane v0.4.16 归档绝对路径，其 SHA-256 为 `0cc662c39978daefa8cfcaa6627054afcb17de166614a0119be4230ad10f1f86`。第九个补丁的 SHA-256 为 `23b8ab6bbb2be1684d3eee2b7a697b7535d7ef4d0bbaf942c7fefc1e53e24c3a`。在原有 Linux 构建依赖上加 `libxml2-dev`。离线验收另需 `sane-utils`、SANE 开发头和 Python 3.11 或更新版本。

```sh
patches="$PWD/analysis/reimplementation/linux-airsane-service"
scratch=$(mktemp -d)
mkdir "$scratch/src"
tar -xzf "$upstream" -C "$scratch/src" --strip-components=1
for name in lineart geometry processing cancel status implicit-region exact-document explicit-region tone; do
    patch --fuzz=0 -d "$scratch/src" -p1 < "$patches/$name-v0.4.16.patch"
done
cmake -S "$scratch/src" -B "$scratch/build" -DCMAKE_BUILD_TYPE=MinSizeRel
cmake --build "$scratch/build" --parallel 4
binary="$scratch/build/airsaned"
digest=$(sha256sum "$binary" | cut -d ' ' -f 1)
python3 "$patches/verify_escl_tone.py" "$binary" "$digest"
```

夹具为服务端单独编译原生 M1136 SANE 模块，输入来自一个只生成合成像素的工作进程。客户端使用其系统 SANE 的 `escl` 模块，通过独立目录内的 Unix socket 请求能力和图像。要使用暂存的开发头，可以在重建时指定 CMake 的 `LIBXML2_INCLUDE_DIR` 和 `LIBXML2_LIBRARY`。客户端夹具的 `--sane-include` 可以指定 SANE 开发头所在目录。[离线验收脚本](verify_escl_tone.py)

## 离线结果

Debian Bookworm ARM64 容器在禁用网络和设备挂载的情况下从九个补丁重建。测试使用 SANE 1.2.1 和 libxml2 2.9.14，候选程序的 SHA-256 为 `d5faa5c09ca2d69b74695c3b89bc535a64ebd047219da3c46fb358571f21d092`。

- 六次真实 `scanimage -d escl:unix:…` 扫描逐字节核对 75 × 75 图像，每次 16,875 字节。Bookworm 的 PDF 解码器将 Gray8 样本复制到三个通道。客户端日志证实它使用了两个 `Support` 别名，默认请求省略两者，线稿客户端拒绝对比度参数。
- 直接 HTTP 的显式中性值与省略字段产生完全一致的 PNG。调整后的 PNG 与静态同值配置下的省略请求完全一致。设置静态值后，能力公布对应 `Normal`，显式中性值仍可恢复原图。九种无效请求均以 `Aborted/0` 结束，错误为 `InvalidScanTicket`。十二次成功调用的工作进程参数和原始像素 SHA-256 与合成输入完全相符。
- 同一候选通过 RGB 与一位线稿的完整交付、五类文档故障、延时状态和 eSCL 选区回归。三个合法选区包括 5100 × 7014 的整幅 600 dpi 合成图。原生 SANE 对比度夹具也通过。

## Pi ARMv6 安装包与网络后端

Pi 从九个补丁构建并打包了 `0.4.16+lineart9`。候选 ELF 为 ARMv6 硬浮点，链接 `libxml2.so.2`，程序 SHA-256 为 `51dbd35f2c6a242bfaf06f2d040425f460f8c13a445c1e36dc42a8a69b178bea`。安装包 SHA-256 为 `d938b7033fa2a1adfc16787195a11b32df725a682b9e3b015976556893aca02a`，带九个补丁和对应上游源码。`dpkg-shlibdeps` 报告 ARM C++ ABI 符号警告，Pi 上的 `ldd -r` 核对通过。[构建与依赖](../../../toolchain/windows-driver-lab/pi-escl-tone9.B2Jyx0/pi-build.txt) · [ARM 安装包](../../../toolchain/windows-driver-lab/pi-escl-tone9.B2Jyx0/m1136-independent-airsane-lineart_0.4.16+lineart9_armhf.deb)

在 Pi 新目录从该 Debian 包内的上游源码和九个补丁独立重建。首轮链接的构建时间与历史 ELF 不同。将原构建时间 `2026-11-30T17:37:31Z` 固定为 `SOURCE_DATE_EPOCH=1796060251`，并将临时源码前缀映射到原记录路径后，重建的 ELF 与原候选逐字节一致，`ldd -r` 也通过。[第一次独立构建](../../../toolchain/windows-driver-lab/pi-escl-tone9.B2Jyx0/pi-rebuild.txt) · [原时间重放](../../../toolchain/windows-driver-lab/pi-escl-tone9.B2Jyx0/pi-replay-installed-build-time.txt)

用随包打包脚本将原 ELF 和重建 ELF 分别重新打包，固定归档时间后两份 Debian 包均为 `e945f6299009fefc79b2b457f1e0e758fc7ed8d5cfd595e42e4af362e68098a2`。再逐项核对重建包的控制及数据成员，重放历史包的 tar 文件时间和 ar 容器时间，得到与最初 `d938b703…` 逐字节一致的完整 Debian 包。重放使用历史归档的时间元数据，包内容来自重新编译和打包。[历史时间清单](../../../toolchain/windows-driver-lab/pi-escl-tone9.B2Jyx0/original-deb-timestamps.txt) · [源码至历史归档的完整回执](../../../toolchain/windows-driver-lab/pi-escl-tone9.B2Jyx0/pi-replay-installed-build-time.txt)

Pi 上的 `sane-utils` 和 `libsane1` 包为 Bookworm `1.2.1-2`。`scanimage -V` 报告的后端版本为 1.1.1。用实际解包的 AirSane 二进制隔离复验，六次客户端交付均为预期的 16,875 字节，九种无效请求均在启动 worker 前拒绝，共十二次成功调用的原始像素和参数匹配。实体 M1136 和移动客户端仍待验收。[ARMv6 客户端回执](../../../toolchain/windows-driver-lab/pi-escl-tone9.B2Jyx0/pi-tone-verification.txt)

同一包内二进制通过精确文档交付、五类文档失败、HTTP 102、线稿及选区回归，13 种无效选区阻止采集，三个有效选区包含 5100 × 7014 的 600 dpi 整幅合成图。lab55 与 lineart9 成对通过隔离升级、回退和卸载。首轮回归启动时缺少输出目录参数和 C 夹具，补齐后从新目录执行通过。USB 缓存计数为 86。[文档和选区回归及成对安装](../../../toolchain/windows-driver-lab/pi-escl-tone9.B2Jyx0/pi-tone-regression-retry.txt)

## lab56 和 lineart9 的实体灰度色调

Pi 临时切换至实际安装的常规 lab56 和 lineart9，以私有 eSCL 套接字发出一个 150 dpi Gray8 作业。eSCL 亮度 500、对比度 317，选区为 `[100,100,300,300]`。一次取图先收到 HTTP 102，再收到 HTTP 200 和设备实报 296 × 300 的 8 位 PNG。30 个 USB 帧含 91,200 字节源图行，移除行填充后的 88,800 个样本经独立参考表核对，与实际 PNG 完全一致。两项调整各有像素可区分，次序倒置也能排除。确认接口释放、原生关闭及空租约，回退核对原包、原队列与服务，`HP_M1136` 恢复空闲并接收作业。[实体扫描及回退回执](../../../toolchain/windows-driver-lab/pi-lab56-escl-tone-physical.aqKPdv/pi-physical-window.txt)
