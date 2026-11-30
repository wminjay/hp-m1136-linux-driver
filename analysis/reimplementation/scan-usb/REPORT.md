# 独立 SCAN 通道与单页采集接线

最新：[完整一次性入口、私有文件与恢复判定](capture-entry-prep/20261126-095913-20997b/REPORT.md)已准备，Pi24项合成测试及CLI预览通过，尚未启动图像采集；340项相关本地回归通过。以下保留首次通道与采集器阶段的证据。

2026-11-26 UTC。本轮完成真实 SCAN 通道的首次独立设置读取，补上 Python 通道适配和调用者驱动的单页 Gray8 采集流程。**完整图像扫描尚未实测，完整驱动目标未完成。** 用户已授权“pi你可以任意操作”；未收到扫描玻璃上是否为非敏感原稿的答复，因此没有启动图像扫描。

## 已有可运行功能

- [`scanner_usb_linux.c`](../../../driver_reimplementation/native/scanner_usb_linux.c) 使用系统 libusb 1.0.26，自有 context/handle，检查固定物理端口、地址、03f0:042a、序列号、配置、alt0、SCAN 接口2及 OUT05/IN85 的512字节bulk端点。失败保留明确结果；短写不续写、不重放，未知计数不当作0。close 与扫描协议的 ReleaseScanResource 分开。
- [`scanner_linux.py`](../../../driver_reimplementation/scanner_linux.py) 将同一原生 API 接到既有 BoundedChannel/ScanBridge。IN 容量按512字节取整，逻辑32字节头读取后的剩余数据完整保留，未消费输入阻止 OUT。异常后未观察到原生返回时保留指针/缓冲区，不重试关闭。库与其 fd 保留至进程结束，避免 fd 路径复用造成 dlopen 取得旧映像。
- [`scanner_capture.py`](../../../driver_reimplementation/scanner_capture.py) 接通 LOCK→SET→START→单页事件/图像→RELEASE→本地关闭，每次显式 step 最多一个命令或一帧。初始模式为150dpi、Gray8、Flatbed；未知设置字保留、ROI显式指定。保存完整原帧，源字节与padding计数独立，输出严格 PGM。缺行、额外行、缺字节、与调用者明确期望宽度不符，或未完成释放/关闭，均不能取得完整结果。不提供期望尺寸时只报告观察到的尺寸，不能据此宣称物理区域或缩放已验证。

## 实际 Pi 设置读取

[本次证据](settings-query/20261126-085232-19a34c/)：新 ARM 原生程序18060字节，SHA256 `55be2799c88a08f5dd0d28f08effbc0536329c5b1de5b4f8cbfe2074f6478773`。以uid1000运行，直接链接真实libusb，没有HP插件/HPMUD依赖。

1. root 使用封存源码核对有效活动作业列表为0和扫描Idle/0，暂时暂停原来active的四个单元，核对固定设备持有者。
2. 独立子进程仅发送一次32字节 ASP GET6。两个实际 IN 返回32和100字节，总132字节；原生子进程wait0，root子进程wait0，SSH wait0。
3. 现有 `Frame` / `ScanJobSettings` 解码器原样解析并重新编码100字节一致。原生接口release、handle close、context exit均有正常返回。
4. 四个原active服务恢复active/running。未触碰已经消费的打印注册表、旧批准或历史目录。

原回复SHA256 `96ae64b6ef5cb39a20c61b463863b175938317779d47e78eab3f9c2ed14235f8`；见 `received/reply.bin`。设置快照为600dpi、layout2、color flag1；它是当时的设备返回，**不是本项目默认值、能力矩阵或实际图像输出证明**。返回的通用区域上限也不能证明15英寸平板或ADF。

本次独立子进程没有发送defaults、reset、LOCK或START，没有移动扫描头或读取纸面图像。标准USB描述符/配置/alt查询和接口生命周期另由原生绑定完成；这里不是全USB总线抓包完整性证明。

## 测试与构建

| 证据 | 实际范围 |
|---|---|
| [本地回归](local-validation/20261126-090320/) | 412项相关回归通过，包含37个原生C场景分别在优化和ASan/UBSan运行；另6项新增采集流程测试通过 |
| [第一次Pi构建](pi-build/20261126-084851-b71a6e/) | GCC `-Werror`、ARMv6/32位，37个C替身场景通过；真实查询程序只编译/静态检查，随后单独执行上述唯一GET |
| [共享库与Python接线](pi-build/20261126-085932-63b1d6/) | 37个C替身场景及6项Python→C→通道集成测试通过；真实共享库12476字节，SHA256 `ddb4771ddb1c60ce52b22300eb3a47d5b35d5cca92a9b9a02324596cc353b1d3`，未加载真实库进行设备操作 |
| [RGB8 首图等待修订构建](pi-build/20261130-224632-48650a/) | Pi ARMv6 通过 37 个 C 替身场景及 10 项 Python 原生绑定测试。共享库为 12,560 字节，SHA-256 `e26167f62be435525780f918a060941076b9c36fd1c0426e41052bef6ff6c536`，包含 `su_read_first_image`。构建期间保留内核的 `usblp` 绑定，仅观察 sysfs 缓存。普通 GET 执行入口拒绝该仅构建回执。 |
| [单页采集Pi模型](capture-model-pi/20261126-091111-38cb13/) | Python3.11/ARM32的6项合成采集场景通过，无native库加载、root、服务动作或USB；包含显式期望宽度检查的当时修订 |

最初本地C测试因尝试赋值libusb版本结构的const成员而编译失败，保留在 `20261126-084553/`。修订只修改替身fixture的版本选择；没有抹去首轮失败。

## 下一步与完整验收缺口

一次性入口、私有原始帧/PGM和维护协调已准备；原稿状态明确后执行首次独立图像扫描。逐项核对真实设置回报、事件顺序、图像子头、行数、源字节、取消/错误恢复及打印扫描交替。当前C绑定只提供同步调用，timeout不是硬截止，未实现主机取消。

打印仍仅有固定独立作业USB正常返回，纸面待确认。更多打印/扫描模式、管理独立传输、Windows TWAIN/WIA/COM/spooler/安装器和其余矩阵均保持开放；本报告不改变完整目标和材料分母。
