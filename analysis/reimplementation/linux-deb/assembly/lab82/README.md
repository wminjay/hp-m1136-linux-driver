# HP M1136 独立 Linux 驱动验收包

面向项目现用的 Raspberry Pi Model B Rev 2 和 Raspberry Pi OS Bookworm armhf。lab82+roi1200 与 lineart11 提供 600 dpi 单面 CUPS 打印、SANE 平板扫描、AirSane eSCL 和 USB/EWS 设备管理，随包提供 `GPL-2.0-or-later` 源码声明与包级 `copyright` 文件，支持双栈（IPv4/IPv6）局域网访问与免驱 AirPrint Avahi 动态广播联动。

1. 解包后运行 `sha256sum -c SHA256SUMS`。
2. 在维护窗口暂停提交，保存原有队列和服务，核对依赖、现场扫描模板及 USB 租约。有未结算事务时先按恢复流程处理。扫描模板位于 `/etc/m1136-independent/sane-template.bin`，旁边需有对应的 `sane-template.sha256`。
3. 使用 `sudo dpkg -i packages/*.deb` 成对安装候选，并运行 `sudo dpkg -V m1136-independent m1136-independent-airsane-lineart`。准备就绪后运行 `sudo /usr/sbin/m1136-cutover activate`。
4. CUPS 本机套接字为 `/run/m1136-independent-cups/cups.sock`，队列为 `M1136Independent`。默认仅使用本机套接字；配置 `/etc/m1136-independent/lan.conf` 时，独立 CUPS 与 AirSane 自动启用双栈局域网监听、同步队列 `Shared Yes`，并在服务运行期间动态发布免驱 AirPrint Avahi 服务，停止或回退时自动撤回。
5. 回退前暂停提交并确认设备已释放。启用过开机接管时运行 `sudo /usr/sbin/m1136-cutover disable-on-boot`；临时窗口运行 `sudo /usr/sbin/m1136-cutover rollback`。`rollback/` 保存项目历史基线 lab33 与 lineart5。

`source/` 包含候选和回退驱动的对应源码，以及 lineart11 的重建入口。lab82 构建时间戳为 `1796520000`，使用 `--full-platen-600-rgb-candidate --full-platen-600-gray-candidate --gray-1200-roi-candidate`。AirSane 包内包含固定的上游归档、补丁和许可证。
