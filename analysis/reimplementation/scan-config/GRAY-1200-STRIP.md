# 1200 dpi Gray8 右缘纵带模型

内部采集档 `gray-1200-right-strip-capture-v1` 只接受 Gray8、1200 dpi、平板和 `[0,750,1169,850]`。线上坐标按上、左、下、右排列，单位为百分之一英寸。纵带宽 1 英寸、高 11.69 英寸，名义为 1200×14,028 像素。旧固定灰度选区和 600 dpi 路径沿用各自限制。纵带目前可经隔离 SANE 测试入口使用，实体资格和 eSCL 客户端接入待验收。[采集档](../../../driver_reimplementation/scanner_capture_profile.py)

投影沿用已存档的实际 GET6 设置模板，模板 SHA-256 为 `9262d357bdc0334036ba282c843fa77c93a2c67bb3f216b10d7ba98e9ea358ac`。100 字节 SET 保留模板其他字段，指定 1200 dpi、Gray 格式 6、平板和四条边，摘要为 `f12906acdc622a9d7639e9f4f34415746cff2c7a8534e7d1dee6af807d971056`。对照归档模板复算和合成原始帧模型均匹配该摘要。模型通过注入的授权回调和独立协议终态检查执行。实体 SET、实际行列、选区尺寸和行跨度仍待单独验收。

## 候选预算

| 项目 | 限制 |
|---|---:|
| 实报列数及行数 | 1,100–1,280 列、13,800–14,200 行 |
| 源行跨度 | 最多 1,536 字节 |
| 最大像素及带填充源数据 | 18,176,000 字节、21,811,200 字节 |
| PGM 与协议数据 | 18 MiB、24 MiB |
| 单帧正文及帧数 | 1 MiB、4,096 帧 |
| 原生采集模型 | 4,096 次调用、64 MiB 提交预留 |
| 原始证据归档及条目 | 80 MiB、8,512 项 |
| 事件日志及清单 | 6 MiB、2 MiB |
| 输出文件系统 | 至少 160 MiB 和 8,600 个可用 inode |
| 采集总期限 | 300 秒，命令及事件空闲期限仍为 30 秒 |

实报范围按现有平板证据和名义纵带给出，待实体标定。源上限为 `1536×14200`；每个图像帧的 32 字节协议头和 24 字节图像子头另计。4,096 次以 16 KiB 为上限的原生提交最多预留 64 MiB；前置查询沿用 128 KiB／256 次。归档保留原生数据、协议帧和 PGM。磁盘预检考虑 80 MiB 归档、18 MiB 同时存在的像素暂存、按实际文件系统块大小计算的文件分配开销和 8 MiB 元数据余量，取该值与 160 MiB 中较大者。预检在创建输出目录和打开采集通道前执行。300 秒是待实测的独立预算，略高于既有 227 秒整平板 600 dpi 灰度 eSCL 记录。不同 DPI 下扫描头走完全程的实际耗时仍需测量。[既有灰度记录](../linux-full-platen-600/GRAY.md)

## 离线验证

```sh
python3 -m unittest -v test_scan_capture_gray1200_strip
```

夹具以文件为后端生成高熵灰度行，源跨度 1,536 字节。图像帧跨行拆分，设备模型在每次已提交命令后才开放其应答，并模拟 512 字节取整、16 KiB 原生读取和剩余输入保留。独立核验器重组 21,547,008 字节源数据，逐行匹配完整 PGM 中的 16,833,600 个灰度样本，确认全部终态、协议 RELEASE 和本机关闭。将末行移除并重新封存摘要后，独立核验依然拒绝。非目标模式、分辨率、区域、缺少分块归档或授权，以及空间或 inode 不足，均在对应前置门槛失败。

无网络、无 USB 的 Debian Bookworm ARM64 容器通过 3 项纵带测试和 317 项回归。纵带模型归档 1,708 个文件，清单记录 60,466,164 字节。原生替身调用 1,357 次，预留 21,567,716 字节，并以合成时钟推进 216 秒。3 项纵带测试耗时 0.876 秒，峰值 RSS 28,080 KiB。PGM SHA-256 为 `be216e4aa5a426cd6f85b06fa97613d70787bdab5378fff6e3446586bfbd0f82`。

Pi ARMv6 使用相同源码以普通用户通过 3 项离线纵带测试。采集及独立核验的测试总耗时约 94.3 秒，峰值 RSS 21,968 KiB。16,833,600 个像素和 1,708 个文件的核验结果与 ARM64 一致，PGM 摘要完全匹配。真实设备吞吐和实体范围仍待验证。[ARMv6 回执](../scan-usb/capture-model-pi/20261130-225942-e7f65f/ssh.stdout)

## 隔离 SANE 客户端

测试构建显式启用 `M1136_SANE_1200_GRAY_STRIP` 并提供私有 worker 路径。`scanimage --mode=Gray --gray-1200-right-strip --resolution=1200` 传入精确纵带选区后，C SANE 在启动 worker 前用同一个匿名输出文件描述符预留 18,176,000 字节。worker 使用离线文件设备模拟采集，独立重放原始帧并经现有 Python 分块发送例程输出。装机 worker 的命令行在读取模板之前拒绝该纵带档。常规分辨率发现仍以 600 dpi 为上限。

在无网络和 USB 的 Debian Bookworm ARM64 容器中，真实 `scanimage` 输出 1200×14,028 的 PGM，全部 16,833,600 个像素与独立核验一致。提前选 1200 dpi、彩色、预览、改变宽度或切换预设均在 worker 启动前拒绝。旧 1200 dpi 方形预设继续通过 1,440,000 像素的模拟维护链路，25 项相关 Python 测试通过。C 夹具确认空间预留失败时不启动 worker，并拒绝短数据、尾随字节和越界几何。[客户端夹具](../linux-sane-backend/verify_1200_gray_strip.py) · [ARM64 回执](../../../toolchain/windows-driver-lab/local-sane1200-strip.M2lSp5/bookworm-scanimage-final.txt)

Pi ARMv6 在看不到 USB 设备节点和 sysfs USB 设备目录的隔离服务环境，以 UID 1000 执行真实 `scanimage` 1.1.1。完整链路约 100.3 秒，子进程峰值 RSS 31,464 KiB。文件核验数量、图像像素数和 PGM 摘要均与 ARM64 一致。旧方形客户端和同一 C 夹具复验一并通过。[Pi 隔离回执](../../../toolchain/windows-driver-lab/local-sane1200-strip.M2lSp5/pi-isolated-scanimage-retry.txt) · [Pi C 夹具回执](../../../toolchain/windows-driver-lab/local-sane1200-strip.M2lSp5/pi-isolated-c-fixture.txt)

## 无 START 设置探测入口

封存的 `gray-1200-right-strip-configure-v1` 接受相同纵带的精确 SET。它只允许 GET、LOCK、SET、RELEASE。根回执记录同一引导和 USB 连接。完整 SET 应答与 RELEASE 才算通过。GET 发现设置不匹配时，在确认清理后恢复服务，并返回独立的非成功状态。该路径只记录配置应答，采集入口和已安装的客户端继续使用各自现有资格。

Pi ARMv6 的只读准备运行通过 70 项模拟测试，预览确认四条操作、固定纵带及完全匹配的 SET 摘要。包摘要为 `7b74375a7bb267a2b2a69cde10cbfcbc3beed2d893d40afc0df3a60a0d22bfda`。准备未取得 root、未打开设备或加载原生库，包尚未执行。地址 5 只表示本次准备的设备缓存，执行前须使用实际恢复后的连接重新准备。[Pi 准备回执](preparation/20261201-000033-88e87c/ssh.stdout)

## 同一锁内的两阶段维护模型

灰度纵带和彩色横带共用私有维护子进程。它在同一把 USB 锁内完成有界的 GET、LOCK、SET、RELEASE 并核验原始配置，随后重新 GET 和确认连接。只有配置已经确认释放、连接和设置都相符时才允许 START。独立核验通过固定的目录描述符读取两阶段归档，将相同 SET、进程退出码、连接、原始命令及保存的回执关联。

Bookworm ARM64 在无网络和 USB 的环境通过 63 项子进程、独立核验、设备模型及配置回归。覆盖正常扫描、GET 不匹配、确认取消、连接变化、空间不足、设备释放不明、篡改回执和重算摘要。归属不明仍保留 USB 占用。实体维护窗口仍需接入单次包消费、进程证据、USB 锁和服务恢复检查。[独立核验](../../../tools/scan_strip_verify.py) · [隔离回执](../../../toolchain/windows-driver-lab/rgb-strip-escl.kJ2Uw2/arm64-strip-proof.txt)

两种条带已有独立的只读准备入口 `tools.scan_pi_strip_capture_prepare`。清单固定两个阶段的计划、命令 SET、归档 GET 模板、ARMv6 原生库及普通子进程的源码。主机按已核对的输入重建远端清单后才记录准备完成。安装版和方形包沿用原接口。隔离 ARM64 测过 5 个打包边界，灰度和彩色准备各自通过 22 项模型。实体 SET 和 START 待验收。[准备入口](../../../tools/scan_pi_strip_capture_prepare.py)

维护窗口在暂停服务前把包摘要登记到 root 专有目录，并把已校验的源码、设置模板和原生库复制到普通用户只读的运行目录。子进程以 UID 1000 运行，在两个阶段开始前分别核对服务和 USB 连接。只有独立核验子进程、同一设备接口、同一空闲租约和未改动的服务配置后，监督进程才恢复原服务集合。失败时记录实际退出状态、租约 inode 和保留阶段，供只读工具复核。[维护窗口](../../../tools/scan_strip_root.py) · [单次登记](../../../tools/scan_strip_registry.py) · [失败回执](../../../tools/scan_strip_recovery_evidence.py)

Pi 的扫描入口由主机重新核验准备包，再通过标准输入交给隔离解释器核对源码摘要。只读检查、目录初始化、实体执行、重连预检和重连恢复各有显式参数。隔离 ARM64 Linux 的 141 项回归验证了源码篡改拒绝、退出码与回执绑定、目录初始化、租约 inode 替换、重连判定、继承只读锁后的单次 GET6 及 1200 dpi 两阶段模型。实际重连判定要求原租约与终止回执吻合、USB 断开及重新枚举、原有服务仍暂停。[受信入口](../../../tools/scan_pi_strip_capture_execute.py) · [重连预检](../../../tools/scan_strip_recovery.py) · [GET6 探针](../../../tools/scan_strip_reconnect_probe.py)

灰度和彩色准备包均在 Pi ARMv6 以 UID 1000 各通过 22 项模型且无跳过。主机重新构建清单并核对远端字节。两份包均固定在当时的 USB 地址 5，实体运行前应使用当前设备地址对应的准备包。[灰度准备回执](strip-capture-preparation/20261201-004220-1f0f6c/reviewed-package.json) · [彩色准备回执](strip-capture-preparation/20261201-004220-a8a9a4/reviewed-package.json)

Pi ARMv6 的受信入口验证了灰度包并创建 root:root 0700 的 `strip-consumed` 和 `strip-windows`，随后只读验证彩色包和同一对目录。两次 SSH 和 root 调用均返回 0，两个目录为空。USB 地址仍为 5，CUPS 三个单元仍暂停，旧扫描租约仍为 `scan`。实体扫描尚未启动。[灰度核验与初始化](strip-capture-execution/20261201-005229-d1ad37/reviewed-result.json) · [彩色只读核验](strip-capture-execution/20261201-005245-332050/reviewed-result.json)

`--restore-reconnect CHILD_SHA256` 使用原准备包和停止回执，每次核验通过的新连接只允许一个恢复尝试。普通探针继承父进程持有的只读锁，成功核对 GET6 及本地 USB 关闭后，root 再检查连接、持有者和原租约。探针及清除意图分别先落盘。只有同一租约 inode 已持久清空并留下回执，才依次恢复原活动服务。测试覆盖探针失败、重连变化、清空同步失败和服务启动失败，分别保留各阶段的证据。完整入口已在 Pi ARMv6 完成只读包核验，当前 USB 地址仍为 5，实体恢复和采集待验收。[恢复监督](../../../tools/scan_strip_restore.py) · [Pi 只读回执](strip-capture-execution/20261201-010051-a8493d/reviewed-result.json)

### USB 地址变化后的重新封装

`python3 -B -m tools.scan_pi_strip_readdress --prepared 原准备目录 --address 新地址` 先在主机回验原准备回执，Pi 再核对原包摘要及所有字节。新包只改 USB 地址和对应输出名，沿用相同源码、模板、原生库和两阶段计划的模型证据。普通暂存进程在发布前后核对同一启动、USB 节点和物理端口。受信执行入口在登记和暂停服务之前再次核对该身份，原包和同源重新封装包共享一次执行登记。旧扫描租约的恢复仍需独立证明。[重新封装入口](../../../tools/scan_pi_strip_readdress.py) · [受信执行入口](../../../tools/scan_pi_strip_capture_execute.py)

隔离 ARM64 Linux 的 154 项测试全部通过，其中 1 项以 UID/GID 1000 单独运行。Pi ARMv6 在地址仍为 5 时拒绝了请求中的地址 6，确认新包及输出目录都未生成，原彩色包随后仍通过只读验证。CUPS 仍暂停且旧租约为 `scan`。实际换址和实扫待验收。[Pi 地址拒绝记录](strip-capture-readdressing/20261201-010635-79e1fc/ssh.stderr) · [原包复验](strip-capture-execution/20261201-010836-fed6d0/reviewed-result.json)
