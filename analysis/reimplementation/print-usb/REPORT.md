# P04/U01：Linux PRINT 原生输出后端首版（仅替身验证）

**新增真实 libusb API 绑定的 C 源码和独立进程入口，不再只是抽象传输接口；但尚未在 Linux/Pi 上构建运行，没有链接/执行真实 libusb，没有打开设备或实际出纸。** 所有本轮可执行测试均链接明确的 fake libusb 符号，不能用它们冒充硬件验证。

- Python **1028项（1016+12）全部通过**，新增12项隔离通过。
- 新C后端的 **64个不同场景**分别通过普通、ASan+UBSan构建；不是128个不同场景。
- 已有PGM整页流程生成的 **56,455字节完整作业**实际送入同一后端函数，在fake bulk调用中逐字节比较，未添加padding、ZLP或重发。
- 151份旧源码/工具/基线、既有原始证据及历史验证JSON未变。没有Pi联系、USB访问、打印扫描、服务修改、新下载或私人图像读取。

## 1. 代码和运行边界

- [`native/print_usb_linux.h/.c`](../../../driver_reimplementation/native/print_usb_linux.c)：`pu_send()`，拥有私有context、所选device handle及PRINT接口，直接调用libusb，不执行HP插件/DLL。
- [`native/print_usb_main.c`](../../../driver_reimplementation/native/print_usb_main.c)：专用单应用线程进程，装载完整普通作业文件，调用一次后端并输出结构化结果。
- [`tools/build_print_usb.sh`](../../../tools/build_print_usb.sh)：**只构建**；Linux且pkg-config版本恰为libusb1.0.26才允许，绝不安装、启动、停服务或访问设备。没有把fake源码/test宏加入生产构建。
- [`tools/print_usb_fake.h/.c`](../../../tools/print_usb_fake.c)：测试专用替身，与生产构建分离。

后端代码按GPL-2.0-or-later提供；链接系统libusb的依赖/许可另行保留，不能据此重新授权原厂材料。没有改动已有Python打印核心、PGM导出器或扫描传输实现，也没有借用扫描的固定OUT05核心当PRINT后端。

### 默认不访问设备

独立入口无参数或参数不全只给用法，`--help`只在本地输出文字。执行需要同时明确三个防误操作标志：

- `--execute`
- `--service-window-confirmed`
- `--usb-lifecycle-ack`

还必须指定当次核验的BUS、ADDRESS、完整端口路径、ASCII序列号、可信作业文件、单调用和总预算。**这些标志不是用户授权、服务仲裁或全系统锁。** 实机前仍须另行取得授权，不能从“继续开发”推导。

生产源码在非Linux平台于libusb初始化之前拒绝，运行时拒绝非1.0.26版本。版本匹配不等于发行版补丁/内核行为已核验。Mac测试对该平台门进行了实际验证；没有用macOS libusb打开设备。

## 2. 设备匹配和固定 PRINT 配置

依据已有 `analysis/focused/usb-scan-preflight-20261103.txt` 的历史描述符，PRINT与SCAN不同：

| 项目 | 本后端限定 |
|---|---|
| VID/PID | 03f0:042a |
| 配置 | 单配置，当前值1 |
| 接口/备用设置 | 接口0，唯一alt0，class/subclass/protocol=7/1/2 |
| 端点 | 恰好bulk OUT01/IN81，最大包512 |
| 实际数据方向 | 只提交OUT01；不读取IN81状态数据 |

历史bus/address/序列号**不自动成为执行参数**。候选匹配先使用bus/address/端口元数据，只打开唯一匹配对象；VID/PID、配置和端点不符即拒绝，不打开其他设备尝试。

打开后，以有明确正timeout的标准IN控制请求读取语言表及UTF-16LE序列号，严格与调用者给定的ASCII序列号比较；不做设备名称模糊匹配。显式关闭auto-detach选项，检查kernel-driver-active；有驱动、查询错误或claim忙均停止，不自动detach。

claim成功事实先登记，再检查超时/停止，避免迟到成功被错记为未取得资源。随后检查当前configuration及GET_INTERFACE=0。整个执行不重新枚举/重开句柄、不切配置或altsetting。每块前再次核对同一device对象的位置元数据；这不是动态现场身份监测，也不是防伪认证。claim只覆盖接口0，不能排除扫描接口、EWS、root进程或设备内部的其他活动。

## 3. 输出、截止与错误语义

### 有界提交，不重放

- 输入是调用者保留且不变的完整作业，1…16MiB。
- 每次bulk OUT最多65536字节，最多256次；只有上一块**返回成功且count等于请求长度**才提交下一块。
- 最后一块保持原始长度；恰好整包也不额外发ZLP，不做512字节补齐。
- 短写（含0）、超时、断连、PIPE、OVERFLOW、其他错误或无效count立即停止，不补发短尾、不重试整块，不发送额外的PJL/重置/取消作业命令。
- 成功/超时且count在合法范围时保留确认字节数。其他错误只保留原始count并标记不确定，不能把初始化的-1或错误计数变成确认零字节。

`all_bytes_confirmed`只是主机传输计数事实。超时后返回全长、末块迟到、停止请求或release失败，即使全部字节有确认，也仍然返回失败。没有PJL状态确认、设备作业完成或纸面输出证明，JSON始终`device_print_verified=false`。

### 同步 API 不承诺硬截止

审查1.0.26 `sync.c`：bulk内部等待完成回调，随后复制actual_length并释放transfer，再返回。事件处理错误可能触发内部cancel并继续等待；因此不能把timeout当作整个调用必然按时结束。

本实现采用**明确受限的同步首版**，不把它接入此前异步扫描ABI，也不声称已经完成生产级可抢占后端：

- monotonic总预算1…300000ms，单调用正timeout最多30000ms；每次native操作前后检查，不延长总预算。
- SIGINT/SIGTERM处理器只置`sig_atomic_t`停止标志；在native调用之间停止。不能抢占卡住的libusb/内核调用。
- 不创建工作线程、异步外部使用者或Python FFI，不在调用未返回时释放buffer/handle。
- 不允许pthread_cancel、longjmp、并发接管或外部强制释放；进程被强杀后的设备结果未知，禁止自动重试。

这消除了“只有替身provider、没有实际API绑定”的代码缺口，但没有消除不可控阻塞、父进程中断证据持久化或生产launcher的验收缺口。

## 4. 资源收尾与重要副作用警告

所有同步调用返回以后，分别尝试一次release、close、exit。独立记录claim尝试/返回码/成功回执，以及release尝试/返回码/返回、close返回和exit返回。`claimed=0`表示没有成功回执，不泛化为任何错误路径都证明内核从未取得接口。

- release失败不覆盖原来的短写/超时错误；若数据全成功但release失败，则整体为cleanup失败。
- close为void返回，只记录调用返回，不能用它抹掉release错误或宣称打印机已经恢复可用。
- 收尾不能因总预算耗尽而直接跳过，也不能在仍阻塞的I/O下面强制执行；收尾本身可能阻塞。
- 不调用`libusb_reset_device`、`clear_halt`、`set_configuration`、`set_interface_alt_setting`、detach/attach或扫描CANCEL。

**不得宣称release/close完全没有设备侧效果。** 公共`libusb_release_interface`文档明确描述SET_INTERFACE/回到第一alt；Linux实现使用USBFS_RELEASEINTERFACE ioctl且可能再经内核释放逻辑。本轮没有取得/审查当前Pi对应的完整内核路径。固定alt0和不主动调用set-alt并不自动证明无端点状态影响。实机前必须核对并单独说明/批准正常open/claim/release/close的生命周期影响，见[实机验证计划](PRINT-VALIDATION-PLAN.md)。

## 5. 作业文件与进程入口的限制

CLI只读可信本地普通文件，拒绝叶子symlink/FIFO/目录/超限，使用O_NOFOLLOW/O_NONBLOCK及读取前后元数据/精确长度核验。读取完整文件后才进入后端，数据保留到同步后端返回。

输入只做既有PJL/ZJS起止封装的**基本检查**，不是完整JBIG验证、manifest验证、签名或不可信数据沙箱。必须使用已经审阅、核验哈希的导出作业和稳定可信的本地目录；不能把一个任意构造的同前缀文件当成可信作业。没有从管道/设备文件流式发送的入口。

JSON输出是结果报告，不是抗进程崩溃的私有事务日志。stdout写失败、强杀或日志丢失意味着调用者可能拿不到结果，不可以再次提交试探。本轮没有自动部署、CUPS集成、服务暂停/恢复、现场身份监听或持久事务日志。

## 6. 测试和可复现证据

64个C场景覆盖完整分块、第二块短写、0字节、超时部分/全长、断连/PIPE/OVERFLOW/IO、负数/超长/未写出count、迟到成功、停止标志、claim后迟到/停止、release失败和双错误、初始化/枚举/open失败、位置/序列/descriptor不符、kernel驱动占用、claim忙、控制读错误、configuration/alt不符、版本/时钟/预算错误、1字节与整块不追加ZLP。

每个fake bulk调用比较确切输入字节，断言endpoint01、长度、正timeout与调用次数；只在模拟同步I/O已返回时允许释放父资源。所有测试状态的分配均归零，仅证明本程序/fake的这些路径，不是libusb/内核资源归零。

12个Python方法通过子进程验证：故障矩阵、Python生成作业进入原生后端、CLI防误操作标志、真实文件边界、错误身份不提交、成功结果不冒充出纸、非Linux平台门与输入文件未改。原生普通/ASan+UBSan各另对已有整页56,455字节作业做逐字节比较。

新ASan+UBSan覆盖本C后端、假provider和C测试；**不覆盖真实libusb/内核/整个CPython，未新增TSan构建**。沿用哈希验证的旧ASan/UBSan故障阳性对照，分别出现预期诊断，未计为通过场景。旧完整独立C/sanitizer套件未另行全部重跑；Python全套中的既有原生集成仍执行。

保留的开发失败：测试替身最初试图赋值libusb_version的const字段，改为两份const实例；Mac严格POSIX特性宏隐藏了stat纳秒字段和O_NOFOLLOW，测试入口显式启用Darwin声明；首轮验证器从错误的哈希分类寻找阳性对照，修正为已有受保护验证记录中的确切哈希。这些失败日志与源码快照保留，没有运行设备或隐藏失败。随后增加claim尝试/返回码独立字段，完整回归再次通过。

```sh
.venv/bin/python tools/validate_print_usb.py  # 只编译/运行fake-linked测试
```

最终记录：[validation.json](validation.json)、[最终日志](validation-run-final.log)。

```text
run: analysis/reimplementation/print-usb/runs/20261110-064617-625128/
validation SHA256: 31da946328c255b9292346f0a5cef57db9ecd9bc7256c193a2e6ce5f23896b71
```

所有native运行均在Mac arm64；Linux生产链接、ARMv6运行、设备接受和实际打印均未测。P04/U01只是获得了新的限定实现，**验收项仍未关闭**。
