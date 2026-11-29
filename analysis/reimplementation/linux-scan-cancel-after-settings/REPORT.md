# Pi 独立扫描设置读取后的取消

基线为 `a7cb1db`。开始采集前先用临时通道完成设置 GET，并核对设备回报与本次计划采用的模板。此前，用户在这段时间取消，已收到信号的执行入口仍会打开采集通道，之后才撤回尚未发送的 LOCK。现在在设置 GET 确认完成、通道关闭后检查取消状态。收到取消时返回 `cancelled-after-settings`，CLI 在本地及协议状态明确时清理共享锁，并返回 130。[采集实现](../../../driver_reimplementation/scanner_capture_run.py)

独立验收器确认退出码、原生 GET 请求和响应、匹配的设置、关闭及没有采集上下文或命令。验收结果使用既有的取消分类，因此封存执行窗口沿用原服务恢复规则。主机回归还覆盖缺少 RELEASE 应答时本地关闭成功、协议 ownership 仍未确认的情况。更新了这一旧测试的预期，并确认错误结果仍被验收器拒绝。[独立验收器](../../../tools/scan_capture_verify.py)

Mac 通过 208 项扫描协议、传输、取消、设置、验收和窗口恢复相关回归。Pi ARMv6 通过其中 46 项，包含伪造事件且重新计算摘要的拒绝用例。实机扫描等待 USB 重连。

构建 `0.1.0~lab6` 时发现私有 `umask 077` 会把控制目录降为 0700，导致 `dpkg-deb` 拒绝。现在在私有暂存目录内将包中目录统一设为 0755，使包权限与调用者的 umask 无关。

Pi 以 `umask 077` 和 `022` 构建的包逐字节一致。解包后的计划入口成功退出，记录显示没有加载 USB 库或打开设备。在隔离 dpkg 根从 lab5 升级至 lab6 后，40 项包文件摘要一致，已有的 `scan` 标记、原 inode 和 `root:lp:660` 权限均保留。核对了生产服务状态和 USB 锁摘要，Pi 实际安装版本仍为 lab5。[隔离升级记录](../../../toolchain/windows-driver-lab/linux-scan-cancel-after-settings.by5rIs/pi-isolated-upgrade.txt)

[ARMHF lab6 包](../../../toolchain/windows-driver-lab/linux-scan-cancel-after-settings.by5rIs/m1136-independent_0.1.0~lab6_armhf.deb)为 93,526 字节，SHA-256 `7bd36a2a7dea4691e103438f5e5476229bd153cd4bd2379ffcb86701ea7354ce`。
