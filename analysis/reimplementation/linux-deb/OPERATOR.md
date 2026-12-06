# HP M1136 的 Pi 候选操作指南

lab82+roi1200（及此前封存的 lab81/lab80）与 lineart11 面向已配置的 Raspberry Pi Model B Rev 2、Raspberry Pi OS Bookworm armhf 和通过 USB 连接的 HP M1136。当前 Pi 生产环境已正式运行 `0.1.0~lab82+roi1200` 与 `0.4.16+lineart11` 并启用 `enable-on-boot` 开机自动接管，随包提供完整 `GPL-2.0-or-later` SPDX 与包级 `copyright`，并在配置 `/etc/m1136-independent/lan.conf` 时自动联动双栈 CUPS 队列共享与免驱 AirPrint Avahi 广播。下方保留候选校验、临时维护窗口与回退操作参考。[最新验收现状](ACCEPTANCE.md) · [源码与许可清单](LICENSES.md) · [历史权属核对记录](ATTRIBUTION-REVIEW.md)

## 文件和校验

可直接解包验收归档，在归档根目录运行 `sha256sum -c SHA256SUMS`。安装文件位于 `packages/`，回退文件位于 `rollback/`。下文逐个下载的命令示例使用平铺目录。[验收归档](../../../toolchain/windows-driver-lab/linux-armhf-lab80-candidate/m1136-independent-armhf-lab80-lineart11-candidate.tar.gz)

将下面两份候选包和两份回退包按原文件名放入同一私有目录。回退包对应验收时原有的 lab33／lineart5。若计划安装前的实际版本不同，先准备该版本的回退包。

- [lab80+roi1200 驱动](../../../toolchain/windows-driver-lab/local-lab80-scan-readiness/m1136-independent_0.1.0~lab80+roi1200_armhf.deb) · [lab80 对应源码](../../../toolchain/windows-driver-lab/local-lab80-scan-readiness/m1136-independent_0.1.0~lab80+roi1200_source.tar.gz)
- [lineart11 AirSane](../../../toolchain/windows-driver-lab/pi-lineart11-native.7v6zja/m1136-independent-airsane-lineart_0.4.16+lineart11_armhf.deb)
- [lab33 驱动回退包](../../../toolchain/windows-driver-lab/linux-armhf-candidate.90Hgzh/m1136-independent_0.1.0~lab33_armhf.deb) · [lineart5 AirSane 回退包](../../../toolchain/windows-driver-lab/linux-armhf-candidate.90Hgzh/m1136-independent-airsane-lineart_0.4.16+lineart5_armhf.deb)

如需从各单件重建完整封存归档，使用 [Git 中的装配清单和命令](BUILD.md#reassemble-a-sealed-candidate)。如现场仍有活动扫描留下的占用，先按 [不安装候选的恢复步骤](PHYSICAL.md#使用候选恢复程序不安装候选包) 处理，不为运行探测器而先升级生产包。

在上述目录核对五份文件。

```sh
sha256sum -c <<'CHECKSUMS'
68e7eb15598c3d593e11bdef47048b2ef6aa74ab1ace79cc46a3b58535d32a09  m1136-independent_0.1.0~lab80+roi1200_armhf.deb
6508460ba91eef244fe9057dbd8e214c12269826f9a379c21b22a692fa5ce1af  m1136-independent_0.1.0~lab80+roi1200_source.tar.gz
6406a492465b2f075e89d03f454442aed8134a52cc716e544b4283a40fbdfc17  m1136-independent-airsane-lineart_0.4.16+lineart11_armhf.deb
4ac47b13c750c81be8b4b205ff89e7319de474c40e045161dced38eb92299de9  m1136-independent_0.1.0~lab33_armhf.deb
b0f002e2bb4ae3671ad6ef077bc2230476a9b0558287d755d1260474a5d14c2f  m1136-independent-airsane-lineart_0.4.16+lineart5_armhf.deb
CHECKSUMS
```

对应源码归档可单独保存。lab80 的重建时间戳为 `1796224914`，启用 `--full-platen-600-rgb-candidate --full-platen-600-gray-candidate --gray-1200-roi-candidate`。lineart11 包内的 `/usr/share/doc/m1136-independent-airsane-lineart/` 包含上游源码归档、补丁、许可文本及重建说明。 [驱动重建](BUILD.md) · [AirSane 重建](../linux-airsane-service/FIXED-1200.md#构建与离线验证)

## 安装前检查

可在独立 Linux 目录先解包并预览管理计划。以下命令读取包文件并生成一条计划，`native_library_loaded` 和 `device_opened` 均应为 `false`。这里的地址只用于计划预览。 [管理接口验收](../management-usb/REPORT.md)

```sh
scratch=$(mktemp -d)
dpkg-deb -x ./m1136-independent_0.1.0~lab80+roi1200_armhf.deb "$scratch"
"$scratch/usr/bin/m1136-management" --media-details --address 1 --output "$scratch/preview"
test ! -e "$scratch/preview"
```

现场安装前暂停客户端提交，核对旧队列和独立 spool 无未完成作业，并保存旧活动服务集、队列和 PPD。确认现用设备的 `/etc/m1136-independent/sane-template.bin` 和对应的 `sane-template.sha256` 已配置。安装依赖按当前 Bookworm 的 APT 方案复核。USB 租约有残留事务时，应先完成该事务适用的恢复流程并验证原队列。仅看到打印机重新枚举不足以结算之前的扫描。 [现场核对](PHYSICAL.md) · [扫描中断与恢复](../scan-config/RGB-1200.md#1200-dpi-rgb8-首次实体采集)

## 临时使用与回退

在准备完毕的维护窗口成对安装候选，然后显式切换服务。

```sh
sudo dpkg -i ./m1136-independent_0.1.0~lab80+roi1200_armhf.deb \
  ./m1136-independent-airsane-lineart_0.4.16+lineart11_armhf.deb
dpkg -V m1136-independent m1136-independent-airsane-lineart
sudo /usr/sbin/m1136-cutover activate
```

缺省使用本机套接字。CUPS 队列为 `M1136Independent`，设备 URI 为 `m1136usb:/printer`。AirSane 的正常发现公布 75、150、300、600 dpi。已有管理员 LAN 配置的 Pi 使用实际配置的接口、端口和客户端名单。 [切换验证](../linux-cutover/REPORT.md) · [LAN 配置](../linux-lan-profile/REPORT.md)

独立 CUPS 队列支持在同一 IPP 作业内提交多份经滤镜渲染的 PDF，按整份作业的设置进行逐份或非逐份整理。独立队列也接受 gzip 压缩 PDF；每份 gzip 文档上限为 129 MiB 压缩输入、128 MiB 解压数据和 4096 个压缩成员。超限时整份作业不送 USB。普通文件和经完整性验证的 gzip PDF 的显式页范围若没有命中，跳过该文档；整份为空时正常完成且不打开 USB。普通管道 EOF 不作为空选择凭据。压缩损坏或文档解析失败时不打印其他文档形成的部分作业。[压缩 PDF 空选择](../linux-print-layout/GZIP-IPP.md#verified-empty-selections-in-compressed-pdf-jobs) 直通 ZJS 使用一份文档及 `copies=1`，设备份数由 ZJS 本身指定。[多文档回放](../linux-print-layout/REPORT.md#ipp-jobs-with-more-than-one-document)

```sh
CUPS_SERVER=/run/m1136-independent-cups/cups.sock lpstat -p M1136Independent -v
curl --fail --silent --show-error \
  --unix-socket /run/m1136-independent-airsane/eSCL.sock \
  http://localhost/eSCL/ScannerStatus
```

lab80 保留 lab64 的多份修复，Pi 隔离 IPP 的 17 页两份在逐份整理和不整理两种模式下均输出 34 页。超过 16 MiB 的 ZJS 作业会整份拒绝。固定 1200 dpi 功能限于 Gray8、离左上各一英寸的一英寸方形平板区域。使用 eSCL 时，激活前由管理员设置 root 所有的 `0644` 文件 `/etc/m1136-independent/airsane-fixed-gray-1200`，内容为 `1` 加换行，并提交文档所列显式 PNG 票据。默认发现仍为最高 600 dpi。1200 dpi 条带留在隔离验收入口。 [打印回放](../linux-print-copies-boundary/REPORT.md) · [固定 1200 dpi 票据](../linux-airsane-service/FIXED-1200.md)

后端等滤镜时可取消，不会打开 USB；如果已经尝试实际写入，取消不会自动重放作业或解除未结算占用。[打印取消](../linux-print-status/REPORT.md#等待滤镜输出时取消打印)

完成临时窗口后暂停提交并确认设备释放，在候选工具仍安装时运行 `sudo /usr/sbin/m1136-cutover rollback`。此前启用了开机接管时，使用 `sudo /usr/sbin/m1136-cutover disable-on-boot` 恢复旧服务与开机配置。核对相应回执和原有活动服务后，再成对降级。

```sh
sudo dpkg -i ./m1136-independent_0.1.0~lab33_armhf.deb \
  ./m1136-independent-airsane-lineart_0.4.16+lineart5_armhf.deb
dpkg -V m1136-independent m1136-independent-airsane-lineart
```

回退后核对原队列和 PPD、原活动服务以及原 USB 租约已空。清理本次临时建立的固定 1200 dpi 开关时，保留此前的管理员配置。若有未结算事务或回退被拦截，保留租约、包及现场回执以便恢复。 [回退行为](../linux-cutover/REPORT.md#临时维护窗口) · [现场回执](PHYSICAL.md)
