# Pi 独立 CUPS 单页暂挂演练

## lab26 实体打印

Pi 内核记录到固定端口上地址 4 的打印机断开，并识别同一设备以地址 5 接回。重连工具核对原扫描回执、设备身份和队列，随后清空待恢复的扫描占用，启动独立 CUPS 与 AirSane。实际 CUPS 显示 `M1136Independent`，本地 eSCL 公布 `BlackAndWhite1`。[重连预检](../../../toolchain/windows-driver-lab/pi-physical-recovery.81zLw2/preflight.txt) · [恢复回执](../../../toolchain/windows-driver-lab/pi-physical-recovery.81zLw2/restored.txt)

实际 CUPS 提交 `M1136Independent-4`，输入为已核对的单面 A4 PDF，指定一页一份和关闭封面。首次恢复暂挂作业时，内核 `usblp` 绑定了该打印接口，后端在写入前返回 HOLD。核对共享占用为空、该作业的 USB 尝试文件尚未生成及 USB 节点没有用户态持有者后，只解除地址 5 对应设备的接口 `1-1.3:1.0` 上的 `usblp` 绑定，并恢复同一个作业。

CUPS 记录该作业完成一次。持久尝试记录为 3079 字节，SHA-256 为 `9838d32c97c3a51e88a5105c884e0d6215bd80c7a16d09af5358d959e25243a0`，与已独立解码的单页流一致。USB 占用已清空，独立队列无未完成作业。纸面观察及用同一张测试页完成实体扫描待用户确认。内核接口在再次枚举后的自动处理仍待实现。[实体作业回执](../../../toolchain/windows-driver-lab/pi-physical-recovery.81zLw2/print-completed.txt)

基线为 `01acf8d`。Pi 的生产默认队列 `HP_M1136` 仍使用 HPLIP 的 `hp:/usb/` 后端。为核对重连后要使用的独立路径，在私有 Unix socket 启动了隔离 CUPS，使用已安装 lab9 的 PPD、筛选器和 `m1136usb:/printer` 启动器。测试只暂存 Python 模块，未暂存原生 USB 库。私有队列使用一页 A4 样张、一份、单面，关闭封面。隔离的共享文件预置 `scan`，对应原扫描释放未确认的情形。[演练脚本](rehearse.sh) · [样张记录](../print-cups-single-sheet/REPORT.md)

最初提交为手工暂挂。CUPS 记录作业后，筛选器和后端均无启动记录。对隔离作业执行一次恢复后，筛选器只生成一份 3,079 字节的流，SHA-256 为 `9838d32c97c3a51e88a5105c884e0d6215bd80c7a16d09af5358d959e25243a0`，与已独立解码的样张逐字节一致。独立后端因模拟共享占用返回 3，CUPS 将同一作业无限期暂挂，没有生成打印尝试标记。清除模拟占用后，观察期内后端启动次数仍为一，作业保持暂挂，最后由 CUPS 确认取消。[Pi 演练记录](../../../toolchain/windows-driver-lab/linux-print-held-one-sheet.mU5Mlb/pi-rehearsal-v2.txt)

第一次演练的测试副本因私有 umask 使 `lp` 无法读取复制的 Python 模块，调度器中止了该隔离作业。后续复制保留了包内文件权限，完整演练通过。Mac 上 27 项后端、绑定和重连恢复回归通过。隔离调度器已退出。生产 USB 地址、lab9 安装版本、四项服务状态及调用 ID、队列配置和共享占用摘要在成功演练前后均一致。未使用实体纸张，重连后的实际输出、纸面尺寸和扫描仍待验收。
