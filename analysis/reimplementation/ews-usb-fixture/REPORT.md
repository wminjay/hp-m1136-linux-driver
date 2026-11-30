# M1136 虚拟 USB 与 Windows EWS 启动验收

夹具从本地 Unix 套接字接入 QEMU 的 USB 重定向设备。USB 设备和高速配置描述符与 Pi 上实际读取的 M1136 一致，制造商、产品、序列号及接口名称使用合成字符串。配置包含 PRINT、EWS 和 SCAN 三个接口。EWS 使用 `02/82` 两个 512 字节批量端点和 `83` 中断端点。夹具支持标准枚举及中断接收登记。默认批量传输返回 STALL。启用 `--ews-http` 后，EWS 批量端点只处理固定耗材 GET，返回一份含合成序列号的 HTTP/XML。`--ews-interrupt` 在每次完整耗材回复后经 `83` 发送一份包含序号的 8 字节合成中断。默认中断端点保持空闲。[夹具源码](../../../tools/m1136_usb_fixture.py) · [usbredir 协议](https://github.com/SPICEorg/usbredir/blob/master/usb-redirection-protocol.txt) · [QEMU USB 设备文档](https://www.qemu.org/docs/master/system/devices/usb.html)

## x64 WinPE 三接口绑定与复位后作业

在隔离 x64 WinPE 19041 快照，将 WIA 0.2.0.9、复刻 EWS 内核及实验用 Microsoft USBPRINT 分别绑定至同一虚拟 M1136 的 `MI_02`、`MI_01`、`MI_00`。三个接口均为 Started，复位前后实例 ID 和发布 INF 一致。WIA 微型驱动及滤镜的 COM 激活通过，从 System32 取回的 DLL 与已测试签名包逐字节相同。首轮证书工具拒绝 EWS 的带摘要调用，进入清理前未安装驱动。复跑将 EWS 与 USBPRINT 证书纳入固定名称及摘要校验，错误摘要对照被拒绝，然后成功导入实验用证书。[首轮结果](../../../toolchain/windows-driver-lab/windows-composite-fixture.QHgrMQ/initial-export/Composite/result.txt) · [复跑与回滚](../../../toolchain/windows-driver-lab/windows-composite-fixture.QHgrMQ/retry-export/Composite/result.txt) · [证书校验](../print-signing/WinpeTestCertificate.cs)

复位使一条挂起 EWS 读操作返回 995 和 0 字节。原 EWS 句柄随后取得两次 HTTP 200。USBPRINT 在复位前后均返回 137 字节 IEEE 1284 标识和 `0x18`，复位后的 2,711 字节合成 ZJS 作业分 257 和 2,454 字节完整传输，并与独立参考作业的内容和摘要一致。USBSCAN 探针在复位前后各验证跳过、取消、BMP、彩色 RAW、1 位 RAW 和 8 位 RAW，夹具记录共十次 START 与 RELEASE。[端口复位](../../../toolchain/windows-driver-lab/windows-composite-fixture.QHgrMQ/retry-export/Composite/port-reset.log) · [打印作业](../../../toolchain/windows-driver-lab/windows-composite-fixture.QHgrMQ/retry-export/Composite/print-job.log) · [总线原始日志](../../../toolchain/windows-driver-lab/windows-composite-fixture.QHgrMQ/retry-fixture.log)

复位和作业完成后，用探针提供的打印队列信息经真实 SetupAPI 及 USBPRINT 注册表找回同一 EWS 接口，再取得一次 HTTP 200。三个驱动包和证书均已撤销，驱动清单恢复，WIA COM 注册及 DLL 已移除，测试签名启动项已关闭。12 项夹具回归及 2 项 WIA 采集回归通过。完整 Windows 的 Spooler、WIA 服务及真实硬件仍待验收。本次使用虚拟 USB，用纸 0 张。[队列匹配](../../../toolchain/windows-driver-lab/windows-composite-fixture.QHgrMQ/retry-export/Composite/queue-topology.log) · [独立核验](../../../toolchain/windows-driver-lab/windows-composite-fixture.QHgrMQ/verification.json)

## WinPE 语言监视器短写与 USBPRINT 失败

基线为 `ddf4e86`。x86 和 x64 探针沿用相同的 WinPE、USBPRINT 包与 2,711 字节 ZJS 作业。探针提供已获准作业的内存状态，把复刻的 `lms_write` 与 `lm_base_write` 接到实际 USBPRINT 句柄。下层适配器把首次 `WriteFile` 限为 257 字节，以产生明确的短写。复刻核心的下一次调用仅提交余下的 2,454 字节。两架构均报告确认 2,711 字节，端点 `01` 的全部数据与主机参考作业一致。[x86 输出](../../../toolchain/windows-driver-lab/usbprint-monitor.KYntZh/x86-success.png) · [x64 输出](../../../toolchain/windows-driver-lab/usbprint-monitor.KYntZh/x64-success.png) · [x86 USB 日志](../../../toolchain/windows-driver-lab/usbprint-monitor.KYntZh/x86-success.usb.log) · [x64 USB 日志](../../../toolchain/windows-driver-lab/usbprint-monitor.KYntZh/x64-success.usb.log)

第二轮在原虚拟端口换用 `--print-fail-after 257` 夹具。夹具确认首段，对第二段返回 STALL。两架构的 USBPRINT 均返回 Win32 错误 31。复刻核心只报告已确认的 257 字节，将基础层与上层作业标记为阻塞且输出状态不确定。随后请求重写剩余部分得到 5023，未增加底层写调用。Windows 清除了端点停滞，夹具未收到新的批量写入。四次探针均退出 0。[x86 失败输出](../../../toolchain/windows-driver-lab/usbprint-monitor.KYntZh/x86-fault.png) · [x64 失败输出](../../../toolchain/windows-driver-lab/usbprint-monitor.KYntZh/x64-fault.png) · [x86 USB 日志](../../../toolchain/windows-driver-lab/usbprint-monitor.KYntZh/x86-fault.usb.log) · [x64 USB 日志](../../../toolchain/windows-driver-lab/usbprint-monitor.KYntZh/x64-fault.usb.log)

使用下节的参考作业复现。正常轮运行对应架构探针的 `--monitor-print`，故障轮启动带 `--print-fail-after 257` 的新夹具并运行 `--monitor-print-failure`。16 项主机测试通过。短写是在适配器层限制单次请求产生的，失败来自虚拟 USB 端点。此实验使用探针提供的作业状态，完整 Windows 的 StartDocPort、EndDocPort、Spooler 注册及实体出纸仍待验收。本轮用纸 0 张。[测试结果](../../../toolchain/windows-driver-lab/usbprint-monitor.KYntZh/host-tests-final.log)

## WinPE USBPRINT 作业传输

基线为 `d9ef964`。x86 Windows 10 WinPE 10.0.19041.1288 和 x64 Windows 10 WinPE 19041 都运行 `ews-usb` 的 `--print-job` 入口。x86 使用已有实验介质上的 Microsoft USBPRINT 驱动，x64 在一次性快照中使用此前签名的测试包。探针核对 WinPE、唯一在场的 USBPRINT 接口及合成设备父节点，然后核对 IEEE 1284 ID 和 `0x18` 就绪状态。[Win32 探针](../../../test_ews_usb_win32.c) · [x86 输出](../../../toolchain/windows-driver-lab/usbprint-job.ayUaLJ/check86.png) · [x64 输出](../../../toolchain/windows-driver-lab/usbprint-job.ayUaLJ/check64.png)

复刻 C 编码器在来宾内从 128 × 128 单色点阵生成 600 dpi 单页 PJL/ZJS 作业。两个来宾分别通过 `WriteFile` 写入 257 和 2,454 字节。夹具在批量 OUT `01` 逐段对照独立 Python 实现生成的作业，两个来宾的两段长度和内容均匹配，探针退出 0。完整作业的 SHA-256 为 `487cae077d1f8a9ddeb8bf3fa40a89536fd3db954adf58bd365aff74c5337d68`。[x86 USB 日志](../../../toolchain/windows-driver-lab/usbprint-job.ayUaLJ/fixture-x86.log) · [x64 USB 日志](../../../toolchain/windows-driver-lab/usbprint-job.ayUaLJ/fixture-x64.log)

主机核对参考作业的文档和页边界、JBIG 头及尾部填充。JBIG-KIT 独立编码与去除填充后的负载一致，解码逐字节恢复 2,048 个源点阵字节。10 项夹具测试涵盖错误端点、乱序、超长和重复传输。编码器普通构建与 ASan/UBSan 构建各通过 362 项。实验使用虚拟设备，用纸 0 张。完整 Windows 的应用、Spooler、语言监视器与 USB 端口组合以及实体出纸仍待验收。[编码器测试结果](../../../toolchain/windows-driver-lab/usbprint-job.ayUaLJ/encoder-tests/validation.json)

复现时在项目根目录生成 `expected.job`，用夹具的 `--print-job expected.job` 选项接入 `qemu-xhci` 的 USB 重定向设备，再在对应架构的 WinPE 加载 USBPRINT 并执行 `ews-usb-x86.exe --print-job` 或 `ews-usb-x64.exe --print-job`。夹具只确认与当前偏移匹配的数据，完整收齐时记录一次摘要。

```python
from pathlib import Path

from driver_reimplementation.print_job import BASELINE, RasterPage, build_job
from driver_reimplementation.print_zjs import MonoPage

pattern = 0x1136
raster = bytearray()
for _ in range(128 * 128 // 8):
    pattern ^= (pattern << 13) & 0xffffffff
    pattern ^= pattern >> 17
    pattern ^= (pattern << 5) & 0xffffffff
    raster.append(pattern & 255)
page = RasterPage(MonoPage(128, 128, 600, 600, 9, 7, 0, 0), bytes(raster), 32, BASELINE)
Path("expected.job").write_bytes(build_job((page,), max_job_bytes=8192))
```

## x86 WinPE 实测

UTM 所带的 QEMU 10.0.2 使用 `pc`、`-cpu max`、TCG 和 `qemu-xhci` 启动 Windows 10 LTSC 安装介质中的 x86 WinPE 10.0.19041.1288。QEMU 报告设备以 480 Mb/s 接入。Windows 读到完整的 85 字节配置并选择配置 1，注册表列出复合父设备和 `MI_00`、`MI_01`、`MI_02` 三个子接口。[QEMU USB 状态](../../../toolchain/windows-driver-lab/ews-usb-fixture/qemu-usb.txt) · [WinPE 枚举截图](../../../toolchain/windows-driver-lab/ews-usb-fixture/pnp3.png)

用此前 x86 绑定实验中同一未经修改的 INF 和 SYS 执行 `pnputil /add-driver E:\driver\m1136ews.inf /install`。PnP 发布 `oem0.inf` 并将其安装到 USB 总线枚举出的 `MI_01` 实例。对该实例执行 `pnputil /enum-devices /instanceid`，回读候选设备描述、`Started` 和 `oem0.inf`。夹具在安装后记录标准设备状态查询以及 `start interrupt 83 status=0`。实体设备启动仍待验收。[驱动包出处](../wdf-native/REPORT.md#x86-winpe-设备绑定与卸载探针) · [驱动摘要](../../../toolchain/windows-driver-lab/ews-usb-fixture/driver.sha256) · [启动截图](../../../toolchain/windows-driver-lab/ews-usb-fixture/started.png) · [USB 事件](../../../toolchain/windows-driver-lab/ews-usb-fixture/fixture-winpe.log)

PnPUtil 确认已卸载并删除候选包。重新查询同一个 USB 实例显示 `Stopped`，无选中 INF。服务注册表项仍为禁用，`DriverDelete` 和 `DeleteFlag` 均为 1。实验结束后关闭来宾。[卸载与回读截图](../../../toolchain/windows-driver-lab/ews-usb-fixture/post.png)

## x86 WinPE 批量数据传输

`ews-usb-x86.exe` 用 SetupAPI 查找唯一在场的 EWS 接口，并核对 USB 父实例使用夹具的合成序列号。打开接口后，驱动返回 18 字节的设备描述符。探针读取三个传输超时选择器，设为 3000 ms 并逐项核对，结束时恢复并核对原值。[Win32 探针](../../../test_ews_usb_win32.c) · [接口详情 API](https://learn.microsoft.com/en-us/windows/win32/api/setupapi/nf-setupapi-setupdigetdeviceinterfacedetailw)

同一 Windows 句柄连续执行两次现有 `nse_run` 耗材查询。两次均在端点 `02` 写入 114 字节，从端点 `82` 读回 280 字节，解析到 HTTP 200 和合成耗材序列号 `11360001`。来宾和夹具日志的字节数一致，探针返回 0。x64 探针已构建。实体设备传输、完整 Windows 上按打印队列发现 EWS 接口，以及实体中断数据交付仍待验收。[现有 HTTP/XML 实现](../../../driver_reimplementation/native/status_ews.c) · [WinPE 探针截图](../../../toolchain/windows-driver-lab/ews-usb-http/http-pass.png) · [USB 传输记录](../../../toolchain/windows-driver-lab/ews-usb-http/fixture-http.log) · [双架构构建回执](../../../toolchain/windows-driver-lab/ews-usb-http/native-final/build-result.json)

卸载并删除本次发布的 INF 后，重新运行探针在枚举处返回 259（无在场 EWS 接口），夹具没有收到额外批量传输。本次使用无可写磁盘的临时来宾，验证后已关闭。[卸载后探针](../../../toolchain/windows-driver-lab/ews-usb-http/http-after.png)

## x86 WinPE 中断和取消

在 x86 WinPE 上，探针先挂起一个中断等待，再用 `CancelIoEx` 取消并等到 `ERROR_OPERATION_ABORTED`（995）。同一个异步句柄随后两次重新等待，各读回 8 字节并核对相邻的中断序号。同步句柄只在第一次查询前向驱动登记事件。首个中断使事件置位。复位该事件后，第二个中断依然完成 USB 等待，同一个事件在 500 ms 内保持未置位。两个耗材 GET 和超时恢复也通过。驱动沿用此前启动及批量传输所用的 INF 和 SYS。最终复跑收到序号 2 和 3。PnPUtil 卸载后，夹具确认端点 83 停止接收，随后关闭来宾。[Win32 探针](../../../test_ews_usb_win32.c) · [取消 API](https://learn.microsoft.com/en-us/windows/win32/api/ioapiset/nf-ioapiset-cancelioex) · [WinPE 回执](../../../toolchain/windows-driver-lab/ews-usb-irq/irq-final.png) · [USB 中断记录](../../../toolchain/windows-driver-lab/ews-usb-irq/fixture-irq.log) · [卸载回执](../../../toolchain/windows-driver-lab/ews-usb-irq/irq-uninstall.png)

## x86 WinPE 意外拔除与重连

`ews-usb-x86.exe --disconnect` 挂起异步中断请求并登记通知事件，确认两个事件都尚未置位后提示拔除。QEMU 在 xHCI 上热拔掉夹具并返回 `DEVICE_DELETED`。Windows 挂起请求返回 21（`ERROR_NOT_READY`），通知事件置位，SetupAPI 返回 259（无在场接口），旧句柄的描述符查询返回 170（`ERROR_BUSY`）。探针返回 0。[挂起回执](../../../toolchain/windows-driver-lab/ews-usb-detach/armed.png) · [QMP 拔除事件](../../../toolchain/windows-driver-lab/ews-usb-detach/qmp-remove.jsonl) · [拔除结果](../../../toolchain/windows-driver-lab/ews-usb-detach/detached.png)

将同一合成序列号的夹具接回原 xHCI 端口后，Windows 复用已暂存的驱动。新句柄连续完成两次耗材 GET，两次均为 HTTP 200，并恢复三个超时值。第二次在请求挂起时拔除得到同样结果。夹具处理了 QEMU 在停止应答发送期间关套接字的情况，干净退出。随后删除来宾中的驱动包并关闭临时来宾。完整 Windows 和实体 USB 的意外拔除与重连仍待验收。[QMP 重连回执](../../../toolchain/windows-driver-lab/ews-usb-detach/qmp-reconnect.txt) · [重连结果](../../../toolchain/windows-driver-lab/ews-usb-detach/reconnected.png) · [二次拔除回执](../../../toolchain/windows-driver-lab/ews-usb-detach/detached2.png) · [夹具日志](../../../toolchain/windows-driver-lab/ews-usb-detach/fixture-back.log) · [卸载回执](../../../toolchain/windows-driver-lab/ews-usb-detach/detach-clean.png)

## 原厂双架构与复刻版的超时对照

在相同版本的 x86 和 x64 WinPE 10.0.19041.1288 上，未修改的原厂签名 `mvusbews` 包均绑定虚拟 USB `MI_01` 并显示 `Started`。两边都能读取 18 字节设备描述符，并设置、读回、恢复三个超时。写入超时设为 3000 ms 时，原厂两架构的 `WriteFile` 均返回 121（`ERROR_SEM_TIMEOUT`），完成长度为 0，夹具没有收到批量 OUT。只将写入超时改为 0 后，两边均连续两次写入 114 字节，再读回 280 字节。现有解析器得到 HTTP 200 和同一合成序列号，结束后恢复超时并移除两个来宾中的原厂包。[x86 实测](../../../toolchain/windows-driver-lab/ews-original-usb/uninstall-x86.png) · [x64 实测](../../../toolchain/windows-driver-lab/ews-original-usb/uninstall-x64.png) · [包和探针摘要](../../../toolchain/windows-driver-lab/ews-original-usb/media.sha256)

原厂 x86 在 `0x11941`、x64 在 `0x1171d` 使用正数乘数 10000 生成写入期限。KMDF 将正值解释为自 1601 年起计的绝对时间。原厂的运行结果与该期限已经过期相符。在同一 x86 来宾卸载原厂包后，安装复刻版，用同一个探针和原来的虚拟 USB 夹具，以 3000 ms 写入超时连续得到两次 HTTP 200。复刻版测试结束后也删除了驱动包，两台临时来宾均关闭。零写入超时模式只用于隔离对照。完整 Windows、复刻版 x64 加载和实体 EWS 仍待验收。[x86 原厂指令](../../../toolchain/windows-driver-lab/ews-original-usb/write-timeout-x86.txt) · [x64 原厂指令](../../../toolchain/windows-driver-lab/ews-original-usb/write-timeout-x64.txt) · [KMDF 超时契约](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wdfrequest/ns-wdfrequest-_wdf_request_send_options) · [同来宾复刻版结果及卸载](../../../toolchain/windows-driver-lab/ews-original-usb/candidate-uninstall.png)

## x86 WinPE 批量读超时

虚拟设备在收到第一次 114 字节耗材 GET 后暂扣端点 `82` 的应答。x86 WinPE 探针为该端点设置并回读 1000 ms 超时。实际 `ReadFile` 在 1015 ms 后返回 121（`ERROR_SEM_TIMEOUT`），传输 0 字节。usbredir 收到取消，ID 与被暂扣的请求一致。夹具丢弃该请求对应的合成响应，再正常服务后续查询。[KMDF 超时契约](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wdfrequest/ns-wdfrequest-_wdf_request_send_options) · [WinPE 回执](../../../toolchain/windows-driver-lab/ews-usb-timeout/timeout.png) · [USB 取消记录](../../../toolchain/windows-driver-lab/ews-usb-timeout/usb.log)

探针在同一设备句柄上执行两次新的耗材 GET，每次写入 114 字节、读回 280 字节并解析到 HTTP 200。三个原超时值均已恢复并回读。探针返回 0，随后卸载候选包。实体设备在超时后可能仍有旧回复，其恢复行为仍待实测。[卸载回执](../../../toolchain/windows-driver-lab/ews-usb-timeout/uninstall.png) · [夹具回归](../../../toolchain/windows-driver-lab/ews-usb-timeout/fixture-tests.txt)

## 中断超时选择器的原厂对照

在不发送中断数据的同一类虚拟 USB 夹具上，原厂 x86、x64 和复刻版 x86 分别接受选择器 2 的 40 ms 与 120 ms 设置并正确回读。每个设置下，用 `0x226404` 提交的异步请求在调用方等待 800 ms 后仍挂起。调用方得到 258（`WAIT_TIMEOUT`），随后显式取消并等待，才得到请求完成码 995（`ERROR_OPERATION_ABORTED`）。所有探针恢复并回读原选择器值。两个原厂包和复刻候选均已从临时来宾卸载。[原厂 x86 回执](../../../toolchain/windows-driver-lab/ews-interrupt-idle/original-x86.png) · [原厂 x64 回执](../../../toolchain/windows-driver-lab/ews-interrupt-idle/original-x64.png) · [复刻版 x86 回执](../../../toolchain/windows-driver-lab/ews-interrupt-idle/candidate-x86.png) · [Win32 完成等待 API](https://learn.microsoft.com/en-us/windows/win32/api/ioapiset/nf-ioapiset-getoverlappedresultex)

两个原厂版本的 `0x226404` 分支均把请求转交等待队列，分支中没有读取选择器 2 的值。对照结果支持当前复刻行为，即保留可读写的选择器值，中断等待由数据到达、调用方取消或设备状态变化结算。完整 Windows 和实体设备上的相关行为仍待验收。[原厂 x86 等待分支](../../full-driver/decompiled/mvusbews.sys-14c-b64244d273/pseudocode.c#L625) · [原厂 x64 等待分支](../../full-driver/decompiled/mvusbews.sys-8664-0e6dfdd66c/pseudocode.c#L902)

## x86 WinPE 描述符返回契约

同一 x86 WinPE 来宾先后加载复刻版和原厂 EWS。两个驱动均返回相同的 18 字节设备描述符、39 字节配置描述符以及三项 UTF-16LE 字符串。USBCCGP 为 `MI_01` 提供仅含接口 1 的配置，保留其三个端点 `02`、`82`、`83`。设备描述符把产品字符串索引设为 6，该索引返回 6 字节的 `EWS`。索引 2 仍返回 34 字节的合成父设备产品名，索引 3 返回 24 字节的合成序列号。夹具在总线上仍提供三接口的 85 字节配置。[微软复合 USB 功能驱动说明](https://learn.microsoft.com/en-us/windows-hardware/drivers/usbcon/how-to-select-a-configuration-for-a-usb-device) · [复刻版回执](../../../toolchain/windows-driver-lab/ews-descriptors/candidate.png) · [原厂回执](../../../toolchain/windows-driver-lab/ews-descriptors/reference.png)

复刻版的五项读取均以恰好足够的缓冲区复跑并逐字节一致。每项将缓冲区缩短一个字节时均返回 122（`ERROR_INSUFFICIENT_BUFFER`），返回长度为 0。原厂对照使用 128 字节缓冲区。两个包均从临时来宾卸载。完整 Windows 和实体设备的描述符验收仍开放。[Win32 探针](../../../test_ews_usb_win32.c) · [夹具控制传输](../../../toolchain/windows-driver-lab/ews-descriptors/usb.log)

## WinPE 批量管道中止与复位

探针用同步句柄发送耗材 GET，再用另一个异步句柄等待夹具暂扣的批量 IN 回复。对选择器 0 执行 `0x22A028` 后，挂起的读取以 995（`ERROR_OPERATION_ABORTED`）完成，传输 0 字节。夹具收到相同 USB 请求 ID 的取消。同步句柄在中止后取得一次 HTTP 200。随后对已空闲的同一管道执行 `0x22A01C`，夹具收到发往端点 `82` 的 `CLEAR_FEATURE(ENDPOINT_HALT)`，同步句柄再次取得 HTTP 200。[KMDF 中止](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wdfusb/nf-wdfusb-wdfusbtargetpipeabortsynchronously) · [KMDF 管道复位](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wdfusb/nf-wdfusb-wdfusbtargetpiperesetsynchronously)

x86 WinPE 19041.1288 和 x64 WinPE 19041.1 的探针均通过。x64 使用此前已核对的测试签名包。两次测试的原读超时值均恢复成功。此处验证使用丢弃旧响应的虚拟夹具。实体管道仍待验收。[x86 探针](../../../toolchain/windows-driver-lab/ews-pipe-maintenance/x86.png) · [x64 探针](../../../toolchain/windows-driver-lab/ews-pipe-maintenance/x64.png) · [x86 USB 轨迹](../../../toolchain/windows-driver-lab/ews-pipe-maintenance/usb.log) · [x64 USB 轨迹](../../../toolchain/windows-driver-lab/ews-pipe-maintenance/usb-x64.log) · [传输顺序核对](../../../toolchain/windows-driver-lab/ews-pipe-maintenance/usb-verified.json)

## WinPE 整 USB 端口复位

探针在批量 IN 读取挂起时调用无输入的端口复位 IOCTL `0x22A014`。x86 WinPE 19041.1288 和带测试签名的 x64 WinPE 19041.1 中，复位均返回 0，原读取返回 995（`ERROR_OPERATION_ABORTED`）且传输 0 字节。USB 轨迹确认同一个请求被取消，中断接收暂停，xHCI 执行端口复位，Windows 重新读取设备描述符、选择配置 1，并恢复端点 `83` 的中断接收。随后同一查询句柄完成两次新的耗材 GET，均返回 HTTP 200，原读超时恢复成功。实体设备和其他 USB 功能在端口复位时的联动仍待验收。[x86 探针](../../../toolchain/windows-driver-lab/ews-port-reset/probe-x86.png) · [x64 探针](../../../toolchain/windows-driver-lab/ews-port-reset/probe-x64.png) · [USB 传输顺序核对](../../../toolchain/windows-driver-lab/ews-port-reset/usb-verified.json) · [KMDF 端口复位契约](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wdfusb/nf-wdfusb-wdfusbtargetdeviceresetportsynchronously)

## x86 WinPE 打印与 EWS 端口复位联动

夹具的 `--usb-print` 为配置 1 的打印接口提供 IEEE 1284 身份和 `0x18` 就绪状态。身份使用实机读取的型号与协议字段，省略固件版本。两字节大端长度计入自身，短请求按实际请求长度返回。协议回归确认未配置、选项关闭及错误接口或配置返回停滞。[实机身份](../../power-query-20261102.json) · [USB 打印类规范](https://www.usb.org/sites/default/files/usbprint11a021811.pdf) · [6 项夹具回归](../../../toolchain/windows-driver-lab/usbprint-fixture/fixture-tests.txt)

在 x86 WinPE 10.0.19041.1288 中，用同一 LTSC 安装介质的 `install.wim` 所带 Microsoft `usbprint.inf` 和 `usbprint.sys` 10.0.19041.1151 执行 `drvload`。设备枚举时请求了 IEEE 1284 身份，并创建型号对应的 USBPRINT 子节点。原生探针 `--printer-class` 核对唯一接口的复合父节点为合成夹具，随后用 `IOCTL_USBPRINT_GET_1284_ID` 校验全部身份文本，返回 137 字节。该版驱动将线上的 `00 89` 长度前缀改为 `89 89`。状态查询使用文档要求的 DWORD 缓冲区，实际报告 1 字节，值为 `0x18`。[USBPRINT 节点](../../../toolchain/windows-driver-lab/usbprint-fixture/probe.png) · [身份 IOCTL](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/usbprint/ni-usbprint-ioctl_usbprint_get_1284_id) · [状态 IOCTL](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/usbprint/ni-usbprint-ioctl_usbprint_get_lpt_status)

用同一虚拟复合设备绑定复刻 EWS 后，先查询打印接口，再用原 EWS 验收入口触发整端口复位。夹具记录相同 ID 的批量读取消、USB 复位、重新选择配置 1 和重新登记中断端点 `83`。EWS 原句柄随后两次收到 HTTP 200。重新打开 USBPRINT 接口后，身份和就绪值均与复位前一致。该 WinPE 没有 Print Spooler 服务。完整 Windows 队列映射、打印作业、扫描联动及实体复位仍待验收。[联动回执](../../../toolchain/windows-driver-lab/usbprint-fixture/reset-final.png) · [USB 传输记录](../../../toolchain/windows-driver-lab/usbprint-fixture/reset-usb.log)

## x64 WinPE 打印与 EWS 端口复位联动

x64 19041.1 平面 WinPE 的原始快照缺少 USBPRINT。直接加载 Windows 10 LTSC x64 安装介质中的 `10.0.19041.1151` 包返回 `0xe000022f`，对应缺少目录。实验为同一 Microsoft 驱动二进制追加了本地测试签名。实验 INF 只匹配 `USB\VID_03F0&PID_042A&MI_00`，引用独立 SYS 文件名和实验目录，保留 USBPRINT 服务与安装设置。原生 Inf2Cat 生成无错误的目录，签名后核对 INF 的 SHA-256 与 SYS 的 Authenticode 目录成员。两套测试证书及驱动均装入同一个一次性快照。[初始加载回执](../../../toolchain/windows-driver-lab/usbprint-fixture-x64/load.png) · [目录生成日志](../../../toolchain/windows-driver-lab/usbprint-fixture-x64/inf2cat.log) · [实验文件摘要](../../../toolchain/windows-driver-lab/usbprint-fixture-x64/sha256.txt)

复位前后的 USBPRINT 查询均返回相同的 137 字节身份和单字节 `0x18` 状态。复位取消了被暂扣的批量读，Windows 返回 995 和零字节。夹具随后观察到配置 1 重选和端点 `83` 重启。复刻 EWS 在原查询句柄上完成两次 HTTP 200 耗材查询。USBPRINT 子节点的 `Device Parameters` 登记了唯一的 `PortName`，类型为 `REG_SZ`，值为 `USB001`。该来宾缺少 Print Spooler 服务，完整 Windows 的队列关联和打印作业仍待验收。[联动回执](../../../toolchain/windows-driver-lab/usbprint-fixture-x64/reset-final.png) · [USB 传输记录](../../../toolchain/windows-driver-lab/usbprint-fixture-x64/usb.log) · [端口注册表回读](../../../toolchain/windows-driver-lab/usbprint-fixture-x64/registry.png)

## WinPE 打印端口到 EWS 接口的原生匹配

WinPE 缺少 Print Spooler，探针只为 `OpenPrinterW`、`GetPrinterW` 和 `ClosePrinter` 提供一个本地队列的回执。生产状态通道的其余路径使用来宾系统实际的 SetupAPI、配置管理器、USBPRINT 子节点注册表、命名互斥量及 EWS 内核 I/O。运行前探针核对来宾为 WinPE，并检查唯一的 EWS 接口来自带合成序列号的夹具。[原生探针](../../../test_ews_queue_topology_win32.c) · [状态通道](../../../driver_reimplementation/native/status_ews_win32.c)

x86 与 x64 各执行两次端口查找。未登记的 `USB999` 返回 1168，无设备读写。输入 `USB001` 后，生产代码只找到一个匹配接口，返回路径与夹具接口一致。夹具分别记录一次 114 字节写和 280 字节读。HTTP 200、耗材序列号 `11360001` 和通道关闭均通过。完整 Windows 的 Winspool 队列查询和实体 USB 待验收。[x86 回执](../../../toolchain/windows-driver-lab/ews-topology-native/probe-x86.png) · [x64 回执](../../../toolchain/windows-driver-lab/ews-topology-native/probe-x64.png) · [x86 USB 日志](../../../toolchain/windows-driver-lab/ews-topology-native/usb-x86.log) · [x64 USB 日志](../../../toolchain/windows-driver-lab/ews-topology-native/usb-x64.log)

## WinPE 两台同型号设备的 EWS 端口分流

在 x86 和 x64 WinPE 先加载第一台虚拟 M1136 的两个功能，再接入第二台。夹具的 `--second-unit` 只改变合成 USB 序列号和耗材序列号。Windows 给两个 USBPRINT 子节点分别登记 `USB001` 和 `USB002`。双机探针核对两条 EWS 路径各自归属哪个复合父节点，随后由原生状态通道进行匹配。探针仍模拟 Winspool 的队列返回值。[x86 回执](../../../toolchain/windows-driver-lab/ews-topology-two/probe-x86.png) · [x64 回执](../../../toolchain/windows-driver-lab/ews-topology-two/probe-x64.png)

两架构中，每个端口只在对应夹具产生一次耗材 GET，分别返回 `11360001` 和 `11360002`。未登记的 `USB999` 返回 1168 且无读写。在一次性 x64 来宾中将第二台的 `PortName` 临时改为 `USB001` 后，查找确认两个匹配并返回 183。两个 USB 套接字均无新增传输。将登记恢复为 `USB002` 后，两个端口重新读到对应设备的耗材。完整 Windows 队列和实体多机行为仍待验收。[冲突回执](../../../toolchain/windows-driver-lab/ews-topology-two/duplicate.png) · [恢复回执](../../../toolchain/windows-driver-lab/ews-topology-two/recovered-x64.png) · [冲突后第一台日志](../../../toolchain/windows-driver-lab/ews-topology-two/usb1-after-conflict.log) · [冲突后第二台日志](../../../toolchain/windows-driver-lab/ews-topology-two/usb2-after-conflict.log)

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

如需复现数据传输，用 `tools/build_wdf_path_win32.py` 构建并将 `ews-usb-x86.exe` 加入数据盘，启动夹具时加上 `--ews-http`，安装驱动后执行探针。启动夹具时改用 `--ews-interrupt`，并给探针加上 `--interrupt`，即可复现中断和取消。运行 `python3 -m unittest discover -s tools -p test_m1136_usb_fixture.py` 可验收套接字协议。[回归源码](../../../tools/test_m1136_usb_fixture.py)

如需复现拔除，用 `--ews-http` 启动夹具，并给 QEMU 加上 `-qmp unix:$work/qmp.sock,server=on,wait=off`。在 WinPE 运行 `ews-usb-x86.exe --disconnect`。等看到 `Interrupt pending` 后，通过 QMP 先发送 `qmp_capabilities`，再发送 `{"execute":"device_del","arguments":{"id":"ews"}}` 并等到 `DEVICE_DELETED`。重连时在不同套接字路径启动第二个相同夹具，通过 `chardev-add` 和 `device_add` 将其接回 `xhci.0` 的原端口。重新执行无参数的探针以核对批量传输。[QMP 设备操作](https://www.qemu.org/docs/master/interop/qemu-qmp-ref.html#device-infrastructure-qdev)

如需复现原厂对照，在隔离 WinPE 中使用已有签名原厂包与对应架构的探针。安装后先无参数运行，再调用 `--write-timeout-zero`。该选项只把选择器 1 设为 0，另两个选择器仍为 3000 ms，结束后逐项恢复原值。

复现批量读超时时，以 `--hold-first-read` 启动新夹具，并运行 `ews-usb-x86.exe --read-timeout`。夹具只暂扣一次读请求。套接字回归同时验证错误 ID 的取消不会丢弃挂起请求。

复现空闲中断对照时，默认启动夹具以保持端点空闲，安装相应驱动后运行 `ews-usb-x86.exe --interrupt-idle` 或同架构 x64 探针。

描述符对照使用默认夹具。对复刻版运行 `ews-usb-x86.exe --descriptors`，对原厂运行 `ews-usb-x86.exe --descriptors-reference`。

中止和复位对照以 `--hold-first-read` 启动新的夹具，然后在相应架构的 WinPE 运行 `ews-usb-x86.exe --pipe-maintenance` 或 x64 探针。每个探针先消耗夹具唯一的一次暂扣，再执行两次成功查询。

复现整端口复位时，使用新的 `--hold-first-read` 夹具，再运行 `ews-usb-x86.exe --port-reset` 或对应的 x64 探针。

复现打印联动时，从 x86 安装介质 `install.wim` 的 `Windows/System32/DriverStore/FileRepository/usbprint.inf_x86_52393bdeebe7a228` 复制同目录的 INF 和 SYS 到数据盘。在隔离 WinPE 加载两个功能的驱动。夹具同时启用 `--usb-print` 和 `--hold-first-read`。依次运行 `ews-usb-x86.exe --printer-class`、`ews-usb-x86.exe --port-reset` 和 `ews-usb-x86.exe --printer-class`。

x64 安装介质对应的目录为 `usbprint.inf_amd64_86cdf3e1f512cca1`。在可丢弃的平面 WinPE 启用测试签名，加载实验 USBPRINT 和匹配架构的复刻 EWS，再重复相同三个步骤。用 `reg query HKLM\SYSTEM\CurrentControlSet\Enum\USBPRINT /s /v PortName` 读取 USBPRINT 子节点的端口值。

复现打印端口查找时，在启动夹具时同时使用 `--usb-print` 和 `--ews-http`。将两个对应架构的功能驱动加载到虚拟设备，再执行 `ews-usb-<架构>.exe --queue-topology`。

复现双机分流时，确认第一台完成驱动加载后，在另一套接字以 `--usb-print --ews-http --second-unit` 启动第二台夹具，通过 QMP 接到同一 xHCI 控制器的另一端口。在 WinPE 执行 `ews-usb-<架构>.exe --two-queue-topology`。
