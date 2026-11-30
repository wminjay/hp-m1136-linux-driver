# AirSane 活动取图作业保留

lineart9 的作业表每 5 秒清理超过 120 秒的空闲条目。M1136 的 `sane_start()` 要等采集工作进程结束后才返回。在这段时间，HTTP 取图可以继续发送 102，扫描仪也可以报告 `Processing`，但作业的空闲时间没有更新。清理线程移除条目后，原 HTTP 请求持有的作业仍在运行，而 `ScannerStatus` 和 `DELETE` 已无法通过原作业 URI 找到它。

第十个补丁在作业表锁内登记活动 `NextDocument` 请求，保持同一条目可查询、可取消。保留期涵盖阻塞的 SANE 调用、文档暂存和 HTTP 响应体写出，也适用于没有 102 的 HTTP/1.0。请求结束时开始计算新的空闲期。等待客户取图的放弃作业及空闲终态仍按原设置过期，终态作业的 404 取图不会重新计时。采集和取消的预算及行为沿用原代码。[源码补丁](job-retention-v0.4.16.patch)

## 构建与隔离复验

第十个补丁在 tone 补丁后应用，SHA-256 为 `8bb816eb2685f39ecc10ed4703246fba9f8ba51c2f4234b65388f7a43eeaea33`。将 `upstream` 设为已固定的 AirSane v0.4.16 归档。

```sh
tools/rebuild_m1136_airsane.sh --lineart10 --binary "$upstream" "$candidate"
digest=$(sha256sum "$candidate" | cut -d ' ' -f 1)
python3 analysis/reimplementation/linux-airsane-service/lineart7-smoke/verify_job_retention.py \
    "$candidate" "$digest"
```

在原生 ARMv6 armhf 上可改用 `--lineart10 --deb` 构建 `0.4.16+lineart10`，依赖驱动仍为 `m1136-independent (>= 0.1.0~lab54)`。新打包层复用已验收的二段式脚本，随包提供十个补丁和复建命令。省略 `--lineart10` 可重放九个补丁的 lineart9，原二段式脚本未改动。[可复现构建](REPRODUCIBLE.md) · [lineart10 打包脚本](../../../tools/build_m1136_airsane_lineart10_deb.sh)

Debian Bookworm ARM64 使用独立 Unix socket 和无设备容器。原默认构建重现了现有 lineart9 的 ELF 摘要 `2a37f6ad6523a4395a88a7f505a49fdf0d477af82870ff39bec6873e724d426a`。将测试空闲期限设为 2 秒、清理间隔设为 1 秒，真实 SANE 模块在合成工作进程中阻塞后，lineart9 重现 `Processing` 且没有 `JobInfo` 的状态。

lineart10 的 AArch64 ELF 摘要为 `9388ca8300407b507faf0440ecc3a5b37ae0c70985e7fa92a0e767564d24a712`。同样的原生 SANE 路径通过以下场景：

- HTTP/1.0 在等待期间保留活动作业。终端收到 200 和完整 PNG 后，状态为 `Completed / 1`，再取图返回 404。
- HTTP/1.1 在清理线程已删除另一个放弃作业后继续保持活动作业可见，发出 102 并完整交付。另一个超过空闲期限的活动作业可以用原 URI 删除，工作进程实际收到取消信号，取图返回 404，状态为 `Canceled / 0`。
- 暂停读取已经编码的 2,364,754 字节响应。即使图像已完成编码，套接字仍有未交付内容，作业在过期时刻之后仍可见。读完后终态按原期限清除。
- 原有线稿、RGB 严格文档以及五种失败输入回归通过。真实 Bookworm `scanimage` 的六次亮度和对比度 eSCL 回归也通过。

在同一隔离容器中，用已验收的 ARMhf 包作为上游打包层的固定夹具，验证两次补丁和元数据重封完全一致。包名、依赖、架构、十个补丁、复建命令及 `md5sums` 已核对。容器确认发布入口仍拒绝在 ARM64 生成 ARMv6 安装包。实际 ARMv6 源码重建见下方。

## Pi ARMv6 原生候选

固定上游归档与十个补丁在 Pi 原生构建了 `0.4.16+lineart10`。Debian 包的 SHA-256 为 `7f513c86d1804e4e88c230502d21d7d90b92bfc940ebee39ce56266b4c6704d6`，包内 AirSane ELF 为 `6ffee1735ec9ab0c71a58348e2386091714fc02efd42508db45f8acfa0c82877`。17 个常规文件通过安装包内校验表核对。ELF 标记 ARMv6、VFPv2 和硬浮点约定。打包工具对 C++ ARM ABI 的 `__aeabi_atexit` 给出警告，Pi 上从实际解包文件运行 `ldd -r` 未报告缺失库或未定义符号。此阶段未安装候选，原队列可继续接单。[原生构建及依赖核对](../../../toolchain/windows-driver-lab/pi-lab56-escl-full-physical.k2FfMx/pi-lineart10-native-build.txt) · [ARM 安装包](../../../toolchain/windows-driver-lab/pi-lab56-escl-full-physical.k2FfMx/m1136-independent-airsane-lineart_0.4.16+lineart10_armhf.deb)

## 600 dpi 整幅实体复验

Pi 临时启用相同的 `lab56+fullplaten` 驱动和新构建的 lineart10。一次 RGB24 整平板取图在旧过期时限之后仍保留同一作业。ScannerStatus 在作业年龄 **133 秒**时显示 Processing／0 张，完整 HTTP 200 之后显示 Completed／1 张，扫描器为 Idle。取图经过 28 个 HTTP 102，427 秒后交付 39,122,913 字节 PNG。

首次验收脚本使用了错误的 XML 命名空间读取 `ImagesCompleted`，因此窗口脚本返回 1。保存的活动状态有正确的 PWG 字段。独立的只读观察器在原请求完成后取得终态，并在收到完整 Content-Length 时再次确认。随后复核了 7,987 项采集文件、正常 RELEASE 和关闭，以及 PNG 的全部 106,709,808 个 RGB 字节。设备实报尺寸为 5072 × 7013。原 CUPS 活跃集、lab33／lineart5 和空租约均已恢复，整个复验只取图一次。[实时活动及终态](../../../toolchain/windows-driver-lab/pi-lineart10-escl-full-physical.w7Deag/pi-terminal-observer.txt) · [独立实机回执](../../../toolchain/windows-driver-lab/pi-lineart10-escl-full-physical.w7Deag/pi-physical-after-harness.txt)
