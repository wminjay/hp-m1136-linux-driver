# TWAIN 原生位图传输增量

已为绑定TWAIN数据源接入 `DAT_IMAGENATIVEXFER/MSG_GET`：默认传输方式从MEMORY改为原包初始化使用的NATIVE，也可显式选择MEMORY。**本轮没有执行Windows PE、安装数据源或采集真实图像，完整驱动未完成。**

## 行为与范围

[`twain_dib.c`](../../../driver_reimplementation/native/twain_dib.c)将已有不可变Gray8/RGB24快照编码为Windows packed DIB。输出有40字节BITMAPINFOHEADER、灰度256项强度调色板，行向下取反并补齐到4字节，彩色RGB转BGR；头、调色板保留字节和行填充全部初始化，源行填充不进入像素。格式依据[Microsoft位图存储说明](https://learn.microsoft.com/en-us/windows/win32/gdi/bitmap-storage)、[头字段定义](https://learn.microsoft.com/en-us/windows/win32/api/wingdi/ns-wingdi-bitmapinfoheader)及[24位像素顺序](https://learn.microsoft.com/en-us/openspecs/windows_protocols/ms-wmf/792153f4-1e99-4ec8-93cf-d171a5f33903)。这是独立编码实现，尚未证明与原包SDK生成的DIB逐字节一致。

[`twain_core.c`](../../../driver_reimplementation/native/twain_core.c)只在状态6接受原生取页，成功返回XFERDONE并进入7。返回值是解锁后的HGLOBAL，应用负责锁定/解锁及最终GlobalFree；源仅保留自己的独立快照，ENDXFER/reset/close释放快照，不释放已交给应用的DIB。该责任与[TWAIN原生传输约定](https://twain.org/wp-content/uploads/2016/03/TWAIN-Specification-version-1.8.3-.pdf)相符。应用可先释放DIB或在逻辑源关闭后继续读取它。

内存分配或锁定失败不改写调用者句柄，保留完整快照和状态6，允许再次取页而不重新采集；锁定失败只释放本次未交付的分配。重复取页、错误状态和不匹配的传输方式会被拒绝。快照释放结果未知时保留原有隔离策略，不重试释放，已交付DIB仍归应用。

可配置provider的ICAP_XFERMECH枚举为NATIVE0/MEMORY2，GETDEFAULT和RESET为0，每次逻辑OPENDS恢复0。固定provider和未绑定ABI测试DS保留MEMORY2默认。原包还支持的file等方式未因此实现。DIB连头部至多64MiB，需在快照之外另行分配；超预算报LOWMEMORY，不能称为大页流式支持。

[原包接口、默认值和来源记录](original-contract.json)及[原生函数指令](native-original-function.asm)确认DG2/DAT0x104/GET、状态6检查、调用者句柄写入和成功转7。原包的SDK编辑、线程/UI、磁盘换入、取消时机和完整颜色路径仍未复刻；原函数等待图像的时机也与当前EnableDS同步采集不同。没有执行原厂代码。

## 验证与产物

- [本地12项检查](validation-20261126-140623/result.json)：优化与ASan/UBSan分别通过固定核心12组、参数12组、原生DIB12组及绑定链路12个场景；另保留12,917例坐标数学对照。使用非零初始分配和不透明句柄，覆盖失败重试、重复取页、状态/方式不匹配、内存边界、独立释放及未知快照释放。
- [192个独立解码案例](../../../test_twain_dib_reference.py)：现有Pillow12.2.0解码C生成的BMP包装，核对Gray/RGB、8种宽度、4种高度、3种DPI的全部像素、方向、分辨率和填充。数据全部合成，未读取私人图像；没有新安装依赖。
- [Pi证据](pi-validation/20261126-140734-7f3b75/ssh.stdout)：ARMv6、4字节指针下，原生/参数/既有核心各12组以及12个绑定场景通过。四次编译、15次fixture运行和SSH wait均为0，用时128.48秒。普通uid1000，无root、USB、服务修改、PE执行或真实扫描。
- [官方1.9头文件核对](header-oracle/result.json)：13个既有公共结构及新增原生triplet、4字节句柄、传输方式常量检查通过。当前私有source结构新增xfer_mech；外部DS_Entry接口未改变。
- [源码、Pi与PE核对](revision-verification.json)：绑定DS28160字节，SHA256 `8676c88a89bd1d95383b639e26b6355970d2d6cb44b93cfb17150ad598529b41`；未绑定DS12800字节，SHA256 `e2c37c94aefe2e24b618cf415235d8e5c0251afff174927f4e0cfe676af2e9d8`。两个DS均只有DS_Entry/序号1、stdcall尾声，未引入原厂/CRT库、自动入口、TLS、延迟导入或可写可执行节。客户端4096字节及摘要保持此前值。
- [独立源码复建](independent-source-validation/result.json)：仅解压源码的新临时目录重建两个DS和客户端，三个PE逐字节一致；包内12项检查再次通过。无需原厂材料，未执行PE。

[源码及测试包](m1136-twain-native-partial.zip)共54文件、110976字节，SHA256 `f05cb2e5d7eb1c4bb950600600a5c0dac0b1fe9645955cd025447b89cf2171ef`，含37个source文件、GPL全文、完整构建定义及[使用/限制说明](package/BUILD.md)。其中绑定DS的EnableDS可能启动扫描，未绑定客户端只验证逻辑ABI。包不含原厂二进制或反编译源码。

[原文件基线](before/source-pins.json)和[现有文件差异](existing-source-changes.diff)保留；旧报告及ZIP继续指向历史修订，本轮不改写其摘要。新文件列在[当前源码清单](current-source-pins.json)。

Windows/DSM实际运行、独立实扫、纸面确认、BW1/其他颜色和单位、file/完整传输、插值及大页、UI/WIA/SDK、安装卸载、并发恢复和x64仍未完成。扫描原稿和Windows环境信息尚未确认。S05/S06及完整目标继续开放。
