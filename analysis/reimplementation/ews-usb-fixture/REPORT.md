# M1136 虚拟 USB 与 Windows EWS 启动验收

夹具从本地 Unix 套接字接入 QEMU 的 USB 重定向设备。USB 设备和高速配置描述符与 Pi 上实际读取的 M1136 一致，制造商、产品、序列号及接口名称使用合成字符串。配置包含 PRINT、EWS 和 SCAN 三个接口。EWS 使用 `02/82` 两个 512 字节批量端点和 `83` 中断端点。夹具支持标准枚举及中断接收登记。批量传输返回 STALL，中断端点保持空闲。[夹具源码](../../../tools/m1136_usb_fixture.py) · [usbredir 协议](https://github.com/SPICEorg/usbredir/blob/master/usb-redirection-protocol.txt) · [QEMU USB 设备文档](https://www.qemu.org/docs/master/system/devices/usb.html)

## x86 WinPE 实测

UTM 所带的 QEMU 10.0.2 使用 `pc`、`-cpu max`、TCG 和 `qemu-xhci` 启动 Windows 10 LTSC 安装介质中的 x86 WinPE 10.0.19041.1288。QEMU 报告设备以 480 Mb/s 接入。Windows 读到完整的 85 字节配置并选择配置 1，注册表列出复合父设备和 `MI_00`、`MI_01`、`MI_02` 三个子接口。[QEMU USB 状态](../../../toolchain/windows-driver-lab/ews-usb-fixture/qemu-usb.txt) · [WinPE 枚举截图](../../../toolchain/windows-driver-lab/ews-usb-fixture/pnp3.png)

用此前 x86 绑定实验中同一未经修改的 INF 和 SYS 执行 `pnputil /add-driver E:\driver\m1136ews.inf /install`。PnP 发布 `oem0.inf` 并将其安装到 USB 总线枚举出的 `MI_01` 实例。对该实例执行 `pnputil /enum-devices /instanceid`，回读候选设备描述、`Started` 和 `oem0.inf`。夹具在安装后记录标准设备状态查询以及 `start interrupt 83 status=0`。实体设备启动及 EWS 数据传输仍待验收。[驱动包出处](../wdf-native/REPORT.md#x86-winpe-设备绑定与卸载探针) · [驱动摘要](../../../toolchain/windows-driver-lab/ews-usb-fixture/driver.sha256) · [启动截图](../../../toolchain/windows-driver-lab/ews-usb-fixture/started.png) · [USB 事件](../../../toolchain/windows-driver-lab/ews-usb-fixture/fixture-winpe.log)

PnPUtil 确认已卸载并删除候选包。重新查询同一个 USB 实例显示 `Stopped`，无选中 INF。服务注册表项仍为禁用，`DriverDelete` 和 `DeleteFlag` 均为 1。实验结束后关闭来宾。[卸载与回读截图](../../../toolchain/windows-driver-lab/ews-usb-fixture/post.png)

## 复现

在私有临时目录中准备两个只读 ISO，分别为 x86 Windows 10 LTSC 安装介质和包含候选 `driver/m1136ews.inf`、`driver/m1136_ews_candidate.sys` 的数据盘。先启动夹具，然后从另一终端启动 QEMU。

```sh
python3 tools/m1136_usb_fixture.py --socket "$work/m1136.sock"

qemu-system-i386 -machine pc -cpu max -accel tcg -m 2048 -smp 2 -nic none \
  -drive "file=$winpe_iso,media=cdrom,readonly=on,index=2" \
  -drive "file=$ews_iso,media=cdrom,readonly=on,index=3" -boot d \
  -device qemu-xhci,id=xhci \
  -chardev "socket,id=m1136,path=$work/m1136.sock" \
  -device usb-redir,bus=xhci.0,chardev=m1136,id=ews
```

在 WinPE 安装界面用 Shift+F10 打开命令行，从实际数据盘路径运行安装命令，按安装输出的 `MI_01` 实例 ID 查启动状态。可用 `pnputil /delete-driver <发布的 INF> /uninstall` 移除本次候选。

两项套接字回归覆盖旧式及协商后的 USB 重定向包头、完整配置描述符、设置配置、EWS 中断登记、批量 STALL 及复位。[回归源码](../../../tools/test_m1136_usb_fixture.py)
