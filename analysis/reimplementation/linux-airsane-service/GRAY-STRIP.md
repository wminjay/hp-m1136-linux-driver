# AirSane 1200 dpi 灰度右缘纵带隔离候选

lineart12 在 lineart11 之后应用右缘纵带补丁，构建入口只输出测试 ELF。运行时默认关闭。隔离进程须同时设置 `M1136_AIRSANE_STRICT_DOCUMENT=1` 和 `M1136_AIRSANE_GRAY_1200_RIGHT_STRIP=1`，并装入带私有 worker 的 `M1136_SANE_1200_GRAY_STRIP` 实验库。现有方形预设开关独立，`ScannerCapabilities` 不公开新选区或分辨率。[源码补丁](gray-1200-right-strip-v0.4.16.patch) · [纵带采集预算](../scan-config/GRAY-1200-STRIP.md)

精确 eSCL 票据须为双轴 1200 dpi、Platen、Grayscale8、`image/png` 和 `escl:ThreeHundredthsOfInches`，四个区域值为 X2250、Y0、W300、H3507。省略或明确提供中性亮度与对比度均可。候选把两项 SANE 色调设为 0 并读回，灰度 gamma 固定为 1。它在同一个作业句柄按下 `gray-1200-right-strip`，依次读回左、上、右、下四个定点边界对应的 `750,0,850,1169`，然后设置和读回 1200 dpi。

只有赢得作业状态转换的取图请求会在打开 SANE 前，对实际 PNG 暂存 FD 预留 20 MiB。预留失败时返回空 HTTP 503，作业为 Aborted／0，采集 worker 未启动。此暂存只接受 1,100–1,280 列和 13,800–14,200 行的完整 Gray8 单页，行跨度必须等于宽度，且完整读到 EOF。HTTP Content-Length 取实际写入位置，预留的尾部不会发送。其他票据保留各自原有尺寸和交付条件。

```sh
tools/rebuild_m1136_airsane.sh --lineart12 --binary "$upstream" "$candidate"
digest=$(sha256sum "$candidate" | cut -d ' ' -f 1)
python3 analysis/reimplementation/linux-airsane-service/verify_escl_gray_strip.py "$candidate" "$digest"
```

第 12 个补丁 SHA-256 为 `4ab1350aa9dd06bb1695beb097fa200556cf3b98e86ab342f3e5f2c022041ee7`。无网络和 USB 设备的 Bookworm ARM64 构建生成 SHA-256 `09052af374fb7a5354c6fab1aacaecbf7419a1b85a2eddc6383e8ad2bcf3045a` 的候选 ELF。旧的固定方形和 75–600 dpi eSCL 回归在该版本通过。[固定方形夹具](verify_escl_1200.py)

隔离回放经真实 AirSane、C SANE 和 Python 分块输出返回 16,886,433 字节的 Gray8 PNG。独立 libpng 读取确认 1200×14,028、完整 EOF 和双轴每米 47,244 像素。全部 16,833,600 个样本的标准 PGM 摘要为 `be216e4aa5a426cd6f85b06fa97613d70787bdab5378fff6e3446586bfbd0f82`，与 1,708 项源数据回执一致。取图期间观测到 Processing／0，HTTP 200 后为 Completed／1，第二次取图返回 404。

功能关闭、仅开旧方形档、严格交付关闭及 12 种无效票据返回空 404。缺少 SANE 预设和模拟的 20 MiB 预留失败返回空 503。所有失败作业均为 Aborted／0，worker 启动数为零。各配置的能力发现响应逐字节一致。[隔离测试](verify_escl_gray_strip.py) · [ARM64 构建与回放](../../../toolchain/windows-driver-lab/gray-strip-escl.KoyUIm/arm64-build-replay.txt)

Pi 原生构建使用板上已暂存的 libxml2 和 ICU 头文件，生成 ARMv6 hard-float ELF，SHA-256 为 `8d0e8eb3c489019ea0a974c4a3e21b80c34b04e6c0141acf0bc747a446f74bd9`。隔离服务以 UID 1000 运行，屏蔽 USB 节点和 sysfs USB 目录。纵带约 103.2 秒交付，客户端先收到 6 个 HTTP 102，再收到 HTTP 200。独立解码所得 16,833,600 个样本、1200 dpi 密度、Content-Length 和终态与 ARM64 一致。出错票据和磁盘预留失败也通过同一隔离复验。旧方形和 75、150、300、600 dpi 的普通票据通过原生回归，联合测试退出码为 0。实体采集仍待验收。[Pi 构建](../../../toolchain/windows-driver-lab/gray-strip-escl.KoyUIm/pi-native-build-retry.txt) · [Pi 隔离回放](../../../toolchain/windows-driver-lab/gray-strip-escl.KoyUIm/pi-isolated-replay.txt)
