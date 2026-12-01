# AirSane 1200 dpi 彩色底边条带隔离候选

lineart13 在 lineart12 之后应用[彩色底边条带补丁](rgb-1200-bottom-strip-v0.4.16.patch)，构建入口只生成测试 ELF。功能默认关闭。隔离服务须设置 `M1136_AIRSANE_STRICT_DOCUMENT=1` 和 `M1136_AIRSANE_RGB_1200_BOTTOM_STRIP=1`，并为 `m1136:flatbed` 加载启用了 `M1136_SANE_1200_RGB_STRIP` 的私有 SANE 库和模拟 worker。公开能力保持 75、150、300 和 600 dpi。

票据须指定 Platen、RGB24、`image/png`、双轴 1200 dpi，区域单位为 `escl:ThreeHundredthsOfInches`，X、Y、宽、高依次为 0、3207、2550、300。可省略色调参数或明确指定中性值。服务在同一 SANE 作业句柄设置并读回中性亮度和对比度，采用 1.0 gamma，再按下 `rgb-1200-bottom-strip`。读回左、上、右、下四个定点边界对应的 0、1069、850、1169 后，服务才设置并读回 1200 dpi。

取得作业的取图请求在打开 SANE 前对实际 PNG 暂存文件预留 40 MiB。暂存写入上限同为 40 MiB，包含最多 39,936,000 个样本、1280 个 PNG 行滤波字节和压缩封装开销。响应使用实际编码长度。RGB8 必须为完整单页、10000–10400 列、1100–1280 行、行跨度为宽度乘三且读到 EOF。预留失败返回空 HTTP 503，作业为 Aborted／0，模拟 worker 未启动。灰度右缘条带维持其 20 MiB 预算。方形和普通票据维持原有交付条件。

```sh
tools/rebuild_m1136_airsane.sh --lineart13 --binary "$upstream" "$candidate"
digest=$(sha256sum "$candidate" | cut -d ' ' -f 1)
python3 analysis/reimplementation/linux-airsane-service/verify_escl_gray_strip.py \
    "$candidate" "$digest" --rgb-bottom-strip
```

补丁 SHA-256 为 `a2457fd234aec78d388bffbe9df85dd1413654532887aabec01f74a1579dd794`。两个独立的离线 Bookworm ARM64 构建生成相同 ELF，SHA-256 为 `99c319c41acc25d607c108f964b3860604b0f9220c83b22af13a1cf71743441d`。`--lineart13 --deb` 被明确拒绝。实体设备的[彩色条带采集](../scan-config/RGB-1200-BOTTOM-STRIP.md)仍待验收。

无网络和 USB 的 ARM64 回放经真实 AirSane、C SANE 和模拟采集输出 36,787,087 字节 PNG。独立 libpng 解码核对 10,200×1,200、双轴每米 47,244 像素、完整 EOF 以及 36,720,000 个 RGB 字节。PPM 摘要 `0b7a1dba32d5af844513b49f0a7c285215e968fcc0629bca471831411da42622` 与 3,186 项源回执一致。取图期间检测到 Processing／0，完整 HTTP 200 后为 Completed／1，第二次取图返回 404。

12 种无效票据和四种功能开关组合均返回空 404。缺少 SANE 预设、模拟耗尽 40 MiB 预留空间均返回空 503。所有失败作业为 Aborted／0，worker 启动数为零。灰度纵带、旧方形及 75–600 dpi 的普通票据在同一 ELF 上通过回归。[ARM64 构建与验证](../../../toolchain/windows-driver-lab/rgb-strip-escl.kJ2Uw2/arm64-build-replay.txt)

Pi ARMv6 从同一上游包及补丁原生构建，ELF SHA-256 为 `f8100ccfa25c81aa36cb59bf9ddbb9ea31b98d47d8bb4fee142dc1675b24af48`。隔离服务用 UID 1000，并屏蔽 USB 设备及 sysfs USB 目录。彩色 PNG 交付耗时 169.3 秒，先返回 11 个 HTTP 102，再返回 HTTP 200。36,787,087 字节 PNG 的密度、解码像素、Content-Length 和作业终态均与 ARM64 一致，错误票据和磁盘预留失败也通过 Pi 复验。同一构建的灰度纵带回归在 107.2 秒交付，核对了全部 16,833,600 个灰度样本及作业终态。实体采集仍待验收。[Pi 构建及隔离回放](../../../toolchain/windows-driver-lab/rgb-strip-escl.kJ2Uw2/pi-native-and-replay.txt)
