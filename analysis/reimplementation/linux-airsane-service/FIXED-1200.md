# AirSane 固定区域 1200 dpi 灰度票据

lineart11 在 lineart10 的作业保留补丁之后加入固定区域票据。它仅用于 `m1136:flatbed`。AirSane 进程需要同时设置 `M1136_AIRSANE_FIXED_GRAY_1200=1` 和 `M1136_AIRSANE_STRICT_DOCUMENT=1`。驱动也须以 `--gray-1200-roi-candidate` 构建，提供同一作业句柄上的 `gray-1200-roi` SANE 按钮。默认服务配置无需更新。标准 ScannerCapabilities 字节保持一致，仍只公开 75、150、300、600 dpi。普通客户端可继续使用标准发现。[源码补丁](fixed-gray-1200-v0.4.16.patch) · [SANE 固定区域设计](../linux-sane-backend/1200-ROI.md)

向该设备的 `/eSCL/ScanJobs` 提交以下 XML，然后请求返回的 `Location` 路径下的 `NextDocument`。坐标单位为 1/300 英寸，区域从左侧及上缘各 1 英寸起，宽和高各 1 英寸。

```xml
<scan:ScanSettings xmlns:scan="http://schemas.hp.com/imaging/escl/2011/05/03"
                   xmlns:pwg="http://www.pwg.org/schemas/2010/12/sm">
  <scan:ColorMode>Grayscale8</scan:ColorMode>
  <scan:XResolution>1200</scan:XResolution>
  <scan:YResolution>1200</scan:YResolution>
  <pwg:InputSource>Platen</pwg:InputSource>
  <pwg:DocumentFormat>image/png</pwg:DocumentFormat>
  <pwg:ScanRegions>
    <pwg:ScanRegion>
      <pwg:ContentRegionUnits>escl:ThreeHundredthsOfInches</pwg:ContentRegionUnits>
      <pwg:XOffset>300</pwg:XOffset>
      <pwg:YOffset>300</pwg:YOffset>
      <pwg:Width>300</pwg:Width>
      <pwg:Height>300</pwg:Height>
    </pwg:ScanRegion>
  </pwg:ScanRegions>
</scan:ScanSettings>
```

AirSane 在启动扫描前验证票据的命名空间、各轴、页源、模式、格式和唯一取图区域。它先选择平板和 Gray，再在取图句柄上按下有效的 SANE 按钮并刷新选项。随后逐一读取四条精确的定点区域边界，设置并读回 1200 dpi。缺少驱动按钮时，作业中止且不会启动采集。带舍入的小数、等效像素单位、重复字段及预览票据会报告 `InvalidScanTicket`。

## 构建与离线验证

上游归档为固定的 AirSane v0.4.16，SHA-256 为 `0cc662c39978daefa8cfcaa6627054afcb17de166614a0119be4230ad10f1f86`。第 11 个补丁的 SHA-256 为 `4e72d141611a81fdaa446e77a4643fde139db188e0f1d0a996810b2582053953`。输出文件需使用当前不存在的路径。

```sh
tools/rebuild_m1136_airsane.sh --lineart11 --binary "$upstream" "$candidate"
digest=$(sha256sum "$candidate" | cut -d ' ' -f 1)
python3 analysis/reimplementation/linux-airsane-service/verify_escl_1200.py \
    "$candidate" "$digest"
```

在原生 ARMv6 armhf 上使用 `--lineart11 --deb` 可生成 `0.4.16+lineart11`。新打包层沿用已验收的布局、动态链接依赖和 `m1136-independent (>= 0.1.0~lab54)` 依赖。该最低版本也支持日常 eSCL；要接收固定区域票据，须另使用带上述 SANE 按钮的实验驱动。现有默认构建和 `--lineart10` 继续重放历史版本。[可复现构建](REPRODUCIBLE.md) · [lineart11 打包脚本](../../../tools/build_m1136_airsane_lineart11_deb.sh)

Debian Bookworm ARM64 的无网络、无 USB 容器中，两次独立编译的 ELF 逐字节一致，SHA-256 为 `94f0f7d3234445c29ff939bc1a9918560bf2572cff1090974757b6d3bbbdd232`。历史 lineart10 仍重现 `9388ca8300407b507faf0440ecc3a5b37ae0c70985e7fa92a0e767564d24a712`。夹具可通过 `--historical BINARY SHA256` 比较历史、关闭、启用三种配置的发现响应。

真实 AirSane、C SANE 后端与 Python 采集工作进程通过私有 Unix socket 和合成协议传输完成取图。PNG 的全部 1,440,000 个灰度样本与预期一致，状态为 `Completed / 1`，再次取图返回 404。工作进程确认两次服务准入、第一次匹配设置后释放、第二次新设置后采集并释放，以及两份回执的摘要关联。28 种无效票据，以及功能关闭、严格交付关闭和缺少 SANE 按钮三种组合，均观察到零次工作进程启动。75、150、300、600 dpi 普通灰度请求、真实 `scanimage` 的 eSCL 色调回归及 12 项固定区域工作进程测试通过。既有区域夹具也通过了 13 个无效区域、普通取图与 5100×7014 的 600 dpi RGB 整幅取图。[票据夹具](verify_escl_1200.py) · [既有区域夹具](../linux-full-platen-600/verify_escl_regions.py)

ARMhf 打包层离线复用了已验收的 lineart10 包作为输入夹具，两个临时目录重封的输出逐字节一致，SHA-256 为 `9822682f5ed23bc40321e65c2e76d13577ee507d388d7fcf3c2ab73b0524240b`。包架构、依赖、11 个补丁、内置复建说明和 `md5sums` 已核对。此回执验证的是打包层。lineart11 的 ARMv6 实体验收见下方。

## Pi 的服务激活和原生驱动包

lab61 的 AirSane 启动器在启动时读取管理员所有的 `/etc/m1136-independent/airsane-fixed-gray-1200`。文件内容为 `1` 和一个换行时，显式 1200 dpi 请求得到启用。此入口保留现有 systemd 服务文件、私有套接字和 LAN 访问配置。43 项服务、切换与工作进程测试分别通过了常规和优化 Python。Pi 已从对应源码原生构建 `0.1.0~lab61+roi1200`，安装包 SHA-256 为 `57bdf7d51722095900fe9fbabb41c171f997144647aabce81eb3846191a82cd8`。与实体 SANE 通过的 lab60 比较，87 个常规文件中仅 AirSane 启动器和同内容的 Python 模块副本变化。lineart11 伴随包及固定票据在下方记录实体结果。[Pi 构建](../../../toolchain/windows-driver-lab/pi-lab61-escl1200.Y2DupY/pi-native-build.txt) · [包内文件对照](../../../toolchain/windows-driver-lab/pi-lab61-escl1200.Y2DupY/payload-delta.txt) · [管理员设置](../linux-deb/BUILD.md)

在 Pi 上用 `saned` 账户执行 lab61 包内启动模块，以私有目录和无设备操作的替身记录实际 exec 的参数。已核对缺省关闭、管理员配置开启、拒绝可写或错误内容配置，以及 CUPS 仍可渲染私有套接字。USB 传输计数一致，原队列仍接单。真实 ARMv6 的固定票据、回执核验器和恢复脚本已放入 Pi 的私有暂存目录，待伴随包构建完成后验证。[包内启动器核验](../../../toolchain/windows-driver-lab/pi-lab61-escl1200.Y2DupY/pi-launcher-opt-in.txt) · [实体静态预置](../../../toolchain/windows-driver-lab/pi-lineart11-native.7v6zja/pi-static-physical-stage.txt)

实体窗口使用的独立核验脚本已用模拟工作进程的两阶段原始回执和 1200 × 1200 合成 PNG 演练。它通过完整证据，并拒绝仅最后一个像素被修改的图像。[核验器演练](../../../toolchain/windows-driver-lab/pi-lineart11-native.7v6zja/local-verifier-rehearsal.txt)

## Pi 上的 1200 dpi 固定选区实机 eSCL

Pi 原生构建 lineart11，安装包 SHA-256 为 `6406a492465b2f075e89d03f454442aed8134a52cc716e544b4283a40fbdfc17`，包内 ELF 为 `6d436a3fe4644d85addceefa60c01cf7e8493e0b4b77fa4d594e699081e7863a`。包内文件校验和 ARMv6 硬浮点属性均通过。与 lineart10 一样，打包时 `dpkg-shlibdeps` 提示 ARM C++ ABI 符号，Pi 的 `ldd -r` 核对全部依赖，没有缺失库或未定义符号。[原生构建和依赖](../../../toolchain/windows-driver-lab/pi-lineart11-native.7v6zja/pi-native-build.txt)

在 lab61／lineart11 窗口内，真实服务进程读取临时管理员开关。ScannerCapabilities 仍公布 75、150、300、600 dpi。一次显式 Gray8 1200 dpi 票据经私有 Unix Socket 提交，取图经过两次 HTTP 102 后返回 HTTP 200，任务结束为 Completed／1 张。PNG 为 1200 × 1200，353,555 字节，双轴密度字段换算约为 1200 dpi。独立重放 20 项无 START 配置回执和 437 项采集回执，确认两阶段使用同一 SET、分别 RELEASE 并正常关闭，PNG 的 1,440,000 个样本都与 USB 原始数据吻合。像素 SHA-256 为 `77da85f207f3cb5b133e780c5ce3350c56a9289ea21739941e0260795bb0bbe6`。

窗口约 134 秒且退出码为 0。回退后再次检查临时开关不存在，lab33／lineart5、原 CUPS 服务、空租约和原打印队列均已恢复。扫描的实际光学尺寸与其他 1200 dpi 区域继续验收。[实体 eSCL 及回退](../../../toolchain/windows-driver-lab/pi-lineart11-native.7v6zja/pi-physical-1200.txt) · [独立回退与 PNG 密度核对](../../../toolchain/windows-driver-lab/pi-lineart11-native.7v6zja/pi-post-window.txt)

## lab63 与 lineart11 包内回归

Pi ARMv6 验证两个 `.deb` 的摘要及完整文件校验表，从包中提取 lineart11 daemon 和 lab63 的真实 C SANE 库。隔离单元隐藏 USB 和 sysfs USB 目录、隔离网络，并仅在单元内把模拟工作进程只读绑定到包使用的绝对路径。eSCL 经私有 Unix 套接字运行，进程映射核对 C SANE 文件标识，库字节与包内 SHA-256 一致。[包内 ELF 核对](../../../toolchain/windows-driver-lab/pi-lab63-lineart11-escl.7tn78D/pi-extract.txt) · [包内回归工具](verify_packaged_escl_1200.py)

包内启动器以 UID 1000 在两个隔离单元执行。管理员文件缺失时，调用环境传入的 `1` 被移除，1200 dpi 方形票据返回 HTTP 404 和 Aborted／0，未启动工作进程。root 专有配置提供 `1` 和换行时，启动器覆盖调用环境中的 `0`。同一方形票据完成一次模拟取图，全部 1,440,000 个灰度样本一致，作业为 Completed／1，再次取图返回 404。两种模式的公开能力字节一致，分辨率为 75／150／300／600 dpi。[包内启动器回归](../../../toolchain/windows-driver-lab/pi-lab63-lineart11-escl.7tn78D/pi-packaged-launcher.txt)

同一对 ELF 另通过 75、150、300、600、1200 dpi 和随后一次 150 dpi 的 eSCL 像素回放。禁用功能、关闭严格交付，以及使用无方形预设的 lab33 SANE 库时均未启动工作进程。lab33 的公开基准为 150／300 dpi。包括灰度纵带和彩色横带在内的 30 种票据都在工作进程启动前被拒绝。真实 `scanimage` 的五种无效组合也未启动工作进程。有效方形组合交付 1200×1200 PGM，所有样本精确一致，文件 SHA-256 为 `899667dd35dead9fba4d29f2393095a63d1b7f11aa704b25bfac0e2ce8222342`。生产仍是 lab33／lineart5，当前旧扫描占用未解除，CUPS 仍暂停。[eSCL 与 scanimage 回放](../../../toolchain/windows-driver-lab/pi-lab63-lineart11-escl.7tn78D/pi-packaged-escl.txt)

## lab75 与 lineart11 包内复验

在 Pi ARMv6 解包并核对 lab75、lineart11 和作为负对照的 lab33。用隔离网络、隐藏 USB 设备及 sysfs USB 目录的单元运行包内 AirSane 和 SANE，固定工作进程路径只在该单元内挂载模型。此轮直接启动包内 daemon，不重复之前的管理员开关启动器验证。

有效的显式 1200 dpi Gray8 票据交付 1200 × 1200 PNG，全部 1,440,000 个样本与模型吻合。作业为 Completed／1，再次取图为 404；随后同一服务进程成功完成 150 dpi。普通能力表仍为 75／150／300／600 dpi。30 种无效票据及功能关闭、关闭严格交付、缺少 SANE 预设三种对照均未启动工作进程。真实 `scanimage` 拒绝五种无效组合，有效请求的 PGM 摘要与 lab63 完全一致。生产包、服务及原 USB 占用未动；并非新版本的实体扫描验收。[Pi 包内复验](../../../toolchain/windows-driver-lab/local-lab75-escl/pi-escl.log) · [生产状态读回](../../../toolchain/windows-driver-lab/local-lab75-escl/production-after.txt)
