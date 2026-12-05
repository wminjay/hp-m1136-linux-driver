# HP M1136 独立 Linux 驱动验收包

面向项目现用的 Raspberry Pi Model B Rev 2 和 Raspberry Pi OS Bookworm armhf。lab81+roi1200 与 lineart11 提供 600 dpi 单面 CUPS 打印、SANE 平板扫描、AirSane eSCL 和 USB/EWS 设备管理，随包提供 `GPL-2.0-or-later` 源码声明与包级 `copyright` 文件。

1. 解包后运行 `sha256sum -c SHA256SUMS`。
2. 在维护窗口暂停提交，保存原有队列和服务，核对依赖、现场扫描模板及 USB 租约。有未结算事务时先按恢复流程处理。扫描模板位于 `/etc/m1136-independent/sane-template.bin`，旁边需有对应的 `sane-template.sha256`。
3. 使用 `sudo dpkg -i packages/*.deb` 成对安装候选，并运行 `sudo dpkg -V m1136-independent m1136-independent-airsane-lineart`。准备就绪后运行 `sudo /usr/sbin/m1136-cutover activate`。
4. CUPS 本机套接字为 `/run/m1136-independent-cups/cups.sock`，队列为 `M1136Independent`。本机 eSCL 套接字为 `/run/m1136-independent-airsane/eSCL.sock`。
5. 回退前暂停提交并确认设备已释放。运行 `sudo /usr/sbin/m1136-cutover rollback`。启用过开机接管时，在降级前运行 `sudo /usr/sbin/m1136-cutover disable-on-boot`。`rollback/` 保存项目现用的 lab33 与 lineart5。核对现场原版本，再成对降级，随后复核原服务和队列。

独立 CUPS 验证完整 gzip 成员。每份 gzip 文档限制为压缩输入 129 MiB、解压数据 128 MiB 和 4096 个成员。普通文件和经完整性验证的 gzip PDF 支持页范围空选择；整份为空时完成但不打开 USB。无法验证的普通管道 EOF 不能作为空选择证明。压缩输入不完整或 Ghostscript 返回失败时不提交部分作业。后端等待滤镜输出时可取消，不会打开 USB；已经开始写入时仍按无法确认结果的流程处理。

SANE 在最后一批像素交付后立即释放图像暂存，同时保留实际参数和 EOF。客户端取得取消读取的结果时，未读暂存也会释放。若设备采集已确认结束但像素尚在交付，取消会终止交付，SANE 不发布部分图像。默认扫描能力为 75、150、300、600 dpi。固定 Gray8 1200 dpi 示例票据位于 `examples/`。使用前创建 root 所有、权限 0644 的 `/etc/m1136-independent/airsane-fixed-gray-1200`，内容为 `1` 加换行。向 `/eSCL/ScanJobs` 提交票据，随后按响应 Location 读取 `NextDocument`。

候选声明 `iproute2` 运行依赖，供旧 AirSane 处于运行状态时的服务切换检查使用。

扫描恢复程序在记录每次连接的一次性探测前先核对探测器及配套原生库，GET6 结算绑定到当次扫描租约。写入探测尝试和恢复意图后重新检查连接、服务和租约；发生变化时保留占用。lab81 的同开机恢复在 volatile journal 轮转掉早期断连记录时，可回退到经校验的 `dmesg` 内核环前缀与当前 journal 联合核验，仍要求故障后同设备的新断连与重连。

`source/` 包含候选和回退驱动的对应源码，以及 lineart11 的重建入口。lab81 构建时间戳为 `1796436000`，使用 `--full-platen-600-rgb-candidate --full-platen-600-gray-candidate --gray-1200-roi-candidate`。AirSane 包内包含固定的上游归档、补丁和许可证。
