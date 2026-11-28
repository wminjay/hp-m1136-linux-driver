# EWS 内核候选与 Windows 环境准备

**整个驱动尚未完成。** 本轮新增独立 EWS KMDF 内核候选源码、Windows 10 x64 构建器与草稿 INF。源码有读写/取消、11 个 IOCTL、中断连续读取、等待请求、事件订阅与 PnP 通知路径，但没有 Windows 加载、真实 USB、签名/安装或内核行为验收，不能替换生产驱动。

## 当前证据

- `build-x64-final/build-result.json`：编译、clang 静态分析、链接均正常退出且无诊断；未签名系统驱动 19,456 字节，SHA256 `09a7ef5f8052c90766d3ab9ed895eb5dc2a1425bf989da9927ef317bf9467bfa`。
- `build-x64-final/structural-audit.json`：native/Windows 10 x64、重定位、校验和、ASLR/NX、GS cookie、官方框架入口与 1.15/444 项绑定核对；依赖仅为 ntoskrnl.exe 和 WDFLDR.SYS。37 条展开记录，其中 24 条 v1、13 条来自开发包的 v2；18 个本组件函数被展开表覆盖，另 4 个叶入口逐条检查无栈修改。**结构检查不等于 Windows 展开或加载测试。**
- `original-bind-facts.json`：两份原系统驱动的实际 PE 绑定均为 **KMDF 1.5.6000、387 项**；原 INF 的安装要求为 **1.9**。不能把协同安装器版本当作原二进制绑定版本。
- 本轮没有连接 Pi、打印、扫描、修改服务/队列或访问用户原稿。此前 Pi 的 274 条用户态模型/构建检查属于此前修订版，本轮没有新增 Pi 内核验证。

## 实现与差异

[内核说明](../../../driver_reimplementation/kernel/README.md)列出接口、所有权及剩余工作。三个顺序队列分别同步，超时/就绪/维护标志使用 interlocked；复位/中止由无自动序列化的工作项处理，不持有队列/驱动等待锁等待目标停止。中断回调每次最多处理 64 个等待者，事件引用在调用进程捕获，并由文件/设备持有。Windows 的正常、错误、取消、移除和电源竞态仍需实际验证。

候选修正了原 x64 写超时使用正数 100ns 时间值、字符串字符/字节容量、未验证选择器与通知缓冲边界等行为，并改为按文件/设备订阅、读取失败停止/排空。以上是明确兼容差异，不是原厂逐字节等价声明。取消复位请求不能证明设备操作没有发生，整端口复位没有新增硬截止。原选择性挂起/唤醒、失败通知、其他机型、x86 与旧系统支持仍待补齐。

候选使用微软公开提供的 WDK/SDK/KMDF 标准支持，不链接 HP 核心。微软工具包保留自己的许可，源码归档不包含工具包或原 HP 二进制。独立内核目录使用 MIT；既有组件许可不变。

## Windows 测试环境

通过 UTM 的正式脚本接口创建了专用 `M1136 Driver Lab x64`（UUID `BDC3CA04-069D-4028-8525-97170877F939`），x86_64 模拟、2 核/4 GiB、64 GiB 空白虚拟磁盘、BIOS、无网络/主机目录/剪贴板/USB共享。初始配置见 `vm-initial-configuration.txt`。尚未安装系统或启动测试。4,898,582,528 字节评估镜像已从微软官方下载，并重新读取全文件计算摘要，与微软校验表完全匹配，见 `windows-media-verification.json`；当前隔离配置经应用重新导出核对，见 `vm-prepared-configuration.json`。未更改现有虚拟机或主机安全设置。

## 完整目标保持开放

Windows 内核加载、Verifier、真实 USB/电源/取消、旧平台/x86、内核与用户态默认通道联调、完整安装/卸载、原 SDK/界面/ABI，以及独立真实扫描成图等尚未完成。没有关闭 U02、G01 或完整复刻门槛。

候选源码归档为 `ews-kernel-candidate-source-v2.zip`；只包含候选源码、构建/审计脚本和对应元数据，不含微软工具包或操作系统镜像。包内源码使用同一外部工具链复建，结果见 `final-check.json`。早期 v1/v2/v3 构建及首份源码归档保留为本轮迭代记录，当前候选仅以 `build-x64-final` 为准。

## 参考依据

- [微软 WDK NuGet 使用说明](https://learn.microsoft.com/en-us/windows-hardware/drivers/install-the-wdk-using-nuget)：官方工具包来源与使用方式。
- [微软 WDF 自动同步说明](https://learn.microsoft.com/en-us/windows-hardware/drivers/wdf/using-automatic-synchronization)、[WDF 队列实现](https://github.com/microsoft/Windows-Driver-Frameworks/blob/main/src/framework/shared/irphandlers/io/fxioqueue.cpp)：队列、回调与完成的同步边界；本地材料摘要另行保留。
- [USB 字符串查询](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wdfusb/nf-wdfusb-wdfusbtargetdevicequerystring)、[PnP 异步通知](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wdm/nf-wdm-ioreporttargetdevicechangeasynchronous)：容量单位和通知副本寿命。
- [微软 Windows 10 21H2 校验表](https://download.microsoft.com/download/9/3/b/93bfb33f-643f-43c9-a36f-cf3611c72187/Windows10Enterprise21H2HashValues.pdf)：2021 Enterprise LTSC Eval x64 en-us DVD9 的 SHA256 为 `E4AB2E3535BE5748252A8D5D57539A6E59BE8D6726345EE10E7AFD2CB89FEFB5`。
