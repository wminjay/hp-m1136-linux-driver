# 原生扫描会话、图像重组与绑定 TWAIN 数据源

已将扫描协议、行重组、Windows USBSCAN传输和TWAIN采集回调接成独立代码链路，生成新的绑定数据源 `m1136_twain_capture_partial.ds`。**没有执行Windows PE或真实扫描；完整驱动仍未完成。** 先前未绑定后端的数据源与其测试包保留。

## 实现范围

[`scanner_acquire.h/.c`](../../../driver_reimplementation/native/scanner_acquire.c)实现调用者驱动的单页会话：GET6取得100字节当前设置，保留未知字后生成选定参数，再LOCK0、SET7、START2，接收9/10/11/5/14/13/12事件，最后RELEASE1并确认。SET头32字节与负载100字节分开提交，没有改成未验证的单次132字节写入。未知/部分写入不会重发。

分帧支持主头和负载的任意分片，保留未消费输入；完整帧采用大端32字节主头与24字节图像子头。Gray6和BRG10行配置重组为顶向下Gray8/RGB24，源字节和padding独立保留。源步长因子必须为1，几何不可中途改变；缺行、缺字节、额外行、错误格式、非零设备状态及事件顺序错误均不能产生成功页面。大小、行数、时间和取消排空均有显式预算。

取消在控制交换之间协调；SET头已发时仍须完成负载及应答，不能留下半条命令。CANCEL3接受ACK3或ABORT4作为已确认的结束，再独立RELEASE。后者依据[原始取消循环指令核对](protocol-contract.json)：`lea edx,[rax-3]`、`cmp edx,1`、`jbe`明确接受操作3与4。初版曾错误等待额外ACK3，已保存[修订前源码](before-abort-contract-fix/pins.json)并修正；不是新增未经证实的重试。独立设备ABORT与用户取消分别记录。

[`scanner_capture_win32.c`](../../../driver_reimplementation/native/scanner_capture_win32.c)将该核心接到上一轮USBSCAN库；[`twain_capture_win32.c`](../../../driver_reimplementation/native/twain_capture_win32.c)实际绑定取得/释放回调。其当前Windows配置为150dpi、Gray8、Flatbed，请求原始ROI为top/left/bottom/right=`0/0/1169/826`，不猜测实际像素尺寸。多个匹配设备时返回NODS；当前不提供物理设备选择UI。

**新的绑定版本在有效的EnableDS调用时可能启动扫描。** 逻辑打开与查询身份不采集；Enable需要应用提供存续的消息窗口，采集整页后才发布XFERREADY。它仅支持无界面、同步取得快照，尚未接通交互取消/预览。窗口预检使用[IsWindow](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-iswindow)，不能保证窗口随后不被销毁；通知失败会走明确的快照释放。相对时间用[GetTickCount](https://learn.microsoft.com/en-us/windows/win32/api/sysinfoapi/nf-sysinfoapi-gettickcount)的无符号差处理单次会话内回绕，测试覆盖该分支；同步系统调用仍不是硬截止保证。

完成页面必须同时满足行完整、EndPage/EndSheet/EndJob、协议释放应答和本地设备关闭。Windows中每个帧/源/像素缓冲区上限8MiB。pending I/O先请求一次主机取消，再观察原请求；未确认完成或协议所有权不明时保留context和缓冲区，向TWAIN报告失败与未解决租约，不将部分图像交付。自动恢复、并发与进程外仲裁仍需继续实现和验证。

协议核心只在底层I/O结果已记录的边界接收新动作；调用者不能在一次写入结果尚未确定时，把对应片段当作“未发送”撤回。主机CancelIo与设备协议CANCEL是两层动作，当前Windows绑定按此顺序分别处理。

## 验证

- [最终本地验证](validation-final/result.json)：7项Python驱动检查通过。原生核心优化/ASan+UBSan各12组；实际绑定DS、USBSCAN、协议、像素及TWAIN内存传输的6个集成场景各跑两种构建。包括重复采集、SET短写、截断行、持续pending、多个设备及无效窗口。全部API/帧/图像均为合成。
- [Python独立对照](../../../test_scanner_acquire_reference.py)：19例比较设置、命令字节/分段、源padding、像素、成功/拒绝及取消结果。覆盖灰度/BRG、不同图像分块、图像事件先于START应答，以及ACK3/ABORT4两种取消完成。
- [Pi ARMv6/32位最终版本](pi-validation/20261126-125518-c03241/ssh.stdout)：12组核心及6个绑定场景通过，两次编译与7次fixture运行wait均为0，SSH wait0。普通uid1000、合成Win32 API；没有root、libusb、服务变更、Windows PE或真实图像采集。第一版Pi结果另存，最终引用的是取消修订后的源码。
- [最终x86 PE与当前源码核对](windows-x86-20261126-c/static-verification.json)：22528字节，SHA256 `5d86eb4652b52e76c61b4532f45d9983fc197a26b139674328bb95ef29ee99e7`。唯一导出DS_Entry/序号1，观察到stdcall `ret 0x14`；26项系统API导入，无CRT、自动入口、TLS、延迟导入或可写可执行节。本地、Pi和构建源码摘要一致。
- [从ZIP单独重建](independent-source-validation/result.json)：在只解压源码包的新临时目录中，重建DS与22528字节产物逐字节相同，包内19例Python对照也通过；没有原厂材料或PE执行。ZIP为89077字节，SHA256 `819a52a9ffa48f0dda775def1b441225e90c5247c4fdce87d32e26e893c4ac43`。

最初Windows编译暴露UINT32最大值枚举的有符号比较问题；[原日志](windows-x86-20261126-a/compile-scanner_acquire.stderr)保留，改为固定宽度宏后通过。首次取消指令检查从未对齐地址开始，未作为证据；最终从已知函数边界重解码，过程记在契约JSON中。

[源码与绑定数据源包](m1136-twain-capture-partial.zip)包含完整对应C源码、构建工具、C测试、Python对照模型、GPL全文及[构建/行为说明](package/BUILD.md)。本轮使用显式既有工具链路径，没有安装工具、修改默认链接或安装数据源。

## 未关闭的范围

首次独立实扫及纸面仍待验收；扫描玻璃原稿和隔离Windows环境尚未确认。Windows实际USBSCAN/DSM/应用运行、完整能力/区域设置、异步UI/取消、更多dpi/BW1/分离RGB流、多页、WIA、x64、资源恢复/争用及安装卸载继续开放。原包reset/default/重试等共享分支未据此称为已复刻。

本轮将S03/S04/S06推进为已有原生代码及绑定链路，不关闭完整扫描、Windows兼容、SDK/UI/安装或整个驱动目标。
