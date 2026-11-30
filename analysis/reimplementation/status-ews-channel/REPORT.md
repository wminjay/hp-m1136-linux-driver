# 默认Windows本地USB EWS通道

2026-11-26：状态服务默认查询/取消回调已接独立Windows用户态通道，包含目标队列查询、USB设备树匹配、互斥量、设备句柄、原超时IOCTL及清理。现有独立状态应用通过原初始化消息中的打印机名称使用该路径，无须外部注入传输，也不加载原厂用户态DLL。

**整个驱动仍未完成。此通道仍要求兼容EWS内核接口已安装；独立内核、原用户库ABI、网络/SCSI分支、Windows运行和真实取消效果均未验收。** 本轮没有执行Windows PE、打开真实USB、修改服务/队列、打印或读取用户图像。

后续在隔离 WinPE 中执行了原生通道的设备匹配和耗材读取。探针提供队列的 Winspool 返回值，生产代码通过真实 SetupAPI、配置管理器和注册表定位 USBPRINT 同机的 EWS 接口，再经候选内核读回耗材。完整 Windows 的队列调用与实体 USB 仍待验收。[原生拓扑验收](../ews-usb-fixture/REPORT.md#winpe-打印端口到-ews-接口的原生匹配)

## 实现与契约

[status_ews_win32.c](../../../driver_reimplementation/native/status_ews_win32.c)对指定打印机调用OpenPrinterW/GetPrinterW level2，验证返回缓冲、字符串及单一USB端口。它枚举GUID `{4CF4B43D-4834-4595-9D59-9F1FEB68B4D1}`的在场接口，沿原始“EWS节点父项→兄弟功能节点→首个子节点”关系读取硬件PortName。必须恰有一个接口匹配，才允许发送命令。重复匹配、坏数据、断裂/循环拓扑及远程、端口池、非USB队列明确失败。

设备路径使用SetupAPI返回的完整字符串打开。Unicode detail数据的路径偏移为4，x86固定部分6字节、x64为8字节；SDK在32位使用pack1、64位使用pack8。[微软SetupAPI头文件](https://raw.githubusercontent.com/microsoft/win32metadata/main/generation/WinSDK/RecompiledIdlHeaders/um/SetupAPI.h)与[接口详情API](https://learn.microsoft.com/en-us/windows/win32/api/setupapi/nf-setupapi-setupdigetdeviceinterfacedetailw)作为布局和调用约定依据。CfgMgr的DEVINST/返回值使用32位DWORD，CR_NO_SUCH_DEVNODE为13，按其[SDK定义](https://raw.githubusercontent.com/microsoft/win32metadata/main/generation/WinSDK/RecompiledIdlHeaders/um/cfgmgr32.h)处理正常枚举终点。

原兼容互斥量名为`Global\{11EF4920-F691-470b-AD55-DEFF58739895}_PORT_mutex`和`Global\`加接口路径去掉开头四个字符的部分。原字母大小写保留。CreateFileW使用原RW访问0xc0000000、share1、OPEN_EXISTING3、同步flags0。等待返回abandoned时，清理会释放已取得的所有权，但不发送设备命令；等待失败/超时不会释放从未取得的所有权。互斥量的取得与释放遵循[微软所有权约定](https://learn.microsoft.com/en-gb/windows/win32/sync/mutex-objects)，没有修改ACL或请求额外特权。

IOCTL0x22600c分别读取选择器0/1/2的超时值，输入/输出均4字节。IOCTL0x22a008接收选择器3与超时DWORD，共8字节。正常返回后逐项恢复三个原值，再关闭设备、释放/关闭bulk互斥量、释放/关闭外层互斥量。失败的释放、关闭、free或恢复不自动重试；原对象和状态保留。恢复失败可能留下变化的驱动局部超时，仍需隔离Windows恢复验收。

默认等待和I/O值均为5000ms，显式区别于原外层90000ms及下层SetOpenTimeout(5000)再乘1000的行为。同步调用和逐次超时不是整体硬截止，慢spooler/EWS仍可阻塞当前UI线程；生产响应性与工作线程/取消策略尚需完成。这两个锁只协调参与原命名协议的EWS客户端，不构成所有PRINT/SCAN服务的全机空闲证明。

[status_controller_win32.c](../../../driver_reimplementation/native/status_controller_win32.c)默认安装原生查询/取消回调，并在平台关闭时关闭原生所有者。既有显式绑定API仍可在控制器初始化前覆盖默认通道。成功查询沿已有路径写入CurrCart及五条耗材历史，取消沿既有固定POST路径；一次失败锁存后不自动重发。HTTP200/202是应用应答，不是物理取消证明。

同步ReadFile/WriteFile/DeviceIoControl使用驻留计数和控制缓冲。异常ERROR_IO_PENDING会保留原句柄、锁、所有者、调用者的整个`nse_exchange`及代码，Close不能释放它们。现有独立应用使用静态状态，在未确认清理时保留至ExitProcess错误边界。直接调用DLL者也必须遵守该生命周期，不能在失败关闭后卸载模块或释放缓冲。

## 验证结果

| 验证 | 当前证据 |
| --- | --- |
| 本机优化/ASan/UBSan | 22个方法通过，34.757秒；每模式388场景，原316加新72 |
| 新原生通道场景 | 队列/拓扑/双锁、超时快照恢复、短写/错误/未完成I/O、清理失败、所属线程，以及默认查询/取消/历史接线 |
| Pi | 274条编译/链接/验证命令通过，245个C模型场景，其中新72个；原请求对照和4种捕获分片检查继续通过 |
| 原程序静态核对 | 两架构mvusbews.dll、mvhlewsi.dll和mvusbews.sys共29个函数块固定哈希 |
| SDK ABI | 每架构39项偏移、8项尺寸编译断言通过 |
| Windows PE | 两架构共6个产物，只交叉编译/静态核对，执行0次 |
| x64静态检查 | 167条unwind、88个入口/代码指针/尾目标覆盖 |

Pi运行证据为[20261127-053525-09644d](pi-validation/20261127-053525-09644d/ssh-result.json)，47份源码/数据及9份验证输入均匹配当前文件；远端197.004秒、SSH全程204.905秒。实际为uid1000、ARMv6、32位指针执行，Win32/注册表/spooler/device API均为模型。源码对象各编译一次再分别链接测试，避免重复编译共同核心。真实Linux EWS库仅编译/链接，未执行；30660字节ARM ELF的SHA256仍为`8b6156a01cfa7143e9a436031889bface0e4552d98e42ca605f91f3496516e30`。

| 文件 | x86字节 | x64字节 |
| --- | ---: | ---: |
| m1136_status_gui_partial.dll | 56832 | 62464 |
| m1136-status.exe | 57856 | 63488 |
| test-status-gui.exe | 8192 | 9216 |

DLL提供40个临时C导出，原38个序号保持，追加NSWRun@39、NSWClose@40；扩大的临时状态结构需要重编调用者。DLL/独立应用/探针分别导入64/72/20个函数，新增的是标准SETUPAPI/CFGMGR32及已有系统模块函数，未导入厂商DLL。原GUI/管道探针字节未变，也未验证原生EWS通道。新通道证据来自合成API的C执行及静态ABI检查，不能扩大为Windows成功。

## 交付与完整性

[部分交付包](m1136-status-ews-channel-partial.zip)为311806字节、82个文件，其中源码/说明/许可证67份、PE6个。SHA256为`bc5fae3a2cc40635167a812d52870dd05e4714da675308fd0c3992d11a9b9353`。构建、接口、限制与生命周期见[BUILD.md](BUILD.md)。包内源码独立重建6个PE并逐字节比较、再运行22个方法，结果见[source-only-rebuild/result.json](source-only-rebuild/result.json)。

打包检查发现本阶段审计函数复用了旧函数的保存回调，曾将新结果误写到旧status-controller的windows-audit.json。保存回调已改为本阶段目录；旧文件从已校验不可变ZIP归档逐字节还原，14份旧证据/PE再次与该归档核对。[完整性修复记录](integrity-repair.json)保留误写摘要、原归档摘要和恢复摘要，归档内也包含该记录。没有以重新生成旧证据替代还原。

上一阶段452份固定输入中，439份保持原哈希；13份受影响接口、测试/构建、布局及进度文档修改均有before副本。新增5份原生所有者/测试文件，连同7份本阶段脚本/说明，共464份当前输入固定。最终校验见[final-check.json](final-check.json)：

```sh
.venv/bin/python -B analysis/reimplementation/status-ews-channel/verify_final.py
```

默认本地USB用户态路径已接线，独立内核/原库ABI、共享网络/SCSI分支、Windows与物理验收仍开放；状态中心全图文/全部按钮、监视器启动器、独立扫描成像、SDK/安装及完整驱动目标继续推进。
