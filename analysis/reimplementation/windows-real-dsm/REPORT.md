# 官方 DSM 接入与通知路由修复

2026-11-28，使用TWAIN Working Group官方DSM 2.5.1，在隔离WinPE x64实际通过36个传输流程、60页合成图像和3个采集中取消流程，`DSM_EXIT=0`。真实DSM完成发现、打开、回调注册、消息/传输路由与关闭；USB仍为有限内存对端。本轮修复生产通知对现代DSM的加载选择，整个驱动保持未完成。

## 实际发现的问题与修复

基线`7caedb5b8fda243542d7d43385633b3115dd1320`只通知`TWAIN_32.DLL`。r1用未修改的生产DS和官方DSM完成发现/打开及三页预览，但Accept后应用始终没有收到XFERREADY；客户端最终在state6/CC0、无不确定状态/无对端活动下失败，GetLastError为126，`DSM_EXIT=1`。该终态与`RETIRE_EXIT=0`、`EMPTY_DIR_EXIT=0`均在控制台实际观察到。

官方`apps.cpp`的AddApp给应用身份加`DF_DSM2`；DSM将该身份传给DS的OPENDS。现在`twain_events_win32.c`依据已保存的应用身份groups中`0x10000000`标志选择`TWAINDSM.DLL`；没有该标志仍走原`TWAIN_32.DLL`。每次通知保持单次加载/解析/调用/释放，不在失败后改投另一个管理器，不重试事件。公开结构及TWAIN1.9能力声明不变，没有宣称实现DF_DS2或DAT_ENTRYPOINT握手。

增加31组主机事件测试，覆盖旧路径、DSM2/APP2组合、现代加载/符号/调用失败且不换管理器，以及OPENDS后修改外部身份不改变保存的路由标志。优化和ASan/UBSan各31组通过，另24种完整事件缓冲检查通过（共3个unittest方法）。原23组旧式行为仍在同一测试中执行。

## 官方工具来源与隔离范围

- 官方发布：[`twain/twain-dsm` v2.5.1](https://github.com/twain/twain-dsm/releases/tag/v2.5.1)，GitHub API公布日期2023-02-10。
- 官方`dsm_020501.zip`：13872729字节，SHA-256 `6d5b520e0d4d524a195aa6ed749edb09d7118eed96c7defb4952bfcdb1590cee`。
- 原包成员`dsm_020501/windows/64/TWAINDSM.dll`：206240字节，SHA-256 `25869f88a2bc76ded62a13aaea9f2084f0165bfdbbb7f46b9c3a43298938d467`。仅依赖Kernel32/User32/Gdi32/Advapi32，不另装VC运行库。
- 原包x86 DLL已提取并记摘要，但本轮未在原生x86 Windows运行。

发布元数据和参考源码通过GitHub连接器读取；连接器不提供二进制下载，ZIP由官方发布地址下载到忽略的toolchain缓存。保留官方LGPL2.1许可。没有将官方DLL、源码或Windows工具加入Git/项目源码包，没有声称数字签名链已验证。

测试机`M1136 Driver Lab Fresh x64`，WinPE x64 `10.0.19041.1288`。官方DSM从应用旁的RAM目录显式加载；没有替换系统DSM。项目测试DS暂放在新建的`X:\Windows\twain_64\m1136-dsm-rN`，供官方默认发现机制扫描；唯一匹配的产品名必须是本项目测试源。客户端所有公共TWAIN调用均经过官方DSM，不直接调用DS_Entry完成传输。私有观察/配置仅用于检查和选择既有测试模式。

每个流程重新打开官方DSM、枚举唯一测试源、打开源并注册真实回调；检查动态应用/源ID、RefCon、回调线程以及关闭后DS/DSM模块引用释放。没有测试通知替身或`TWAIN_32.DLL`预加载。生产默认隐藏流与私有配置的旧worker回退分别覆盖，不将回退模式说成默认行为。

每轮进程终态后，将确切DS从发现目录移至本轮RAM日志目录的`retired-source.ds`保留，再移除空的本轮子目录。r1/r2两个移动及空目录移除返回码均为0。这是WinPE RAM内的临时发现暂存，不是PnP安装/卸载或完整Windows部署验收。没有触碰宿主/原暂停VM的系统目录或真实USB。

## 原生结果

| 路径 | 流程 | 合成页 |
|---|---:|---:|
| 共享预览三页、Accept与逐页导出 | 12 | 36 |
| 默认隐藏界面流队列 | 12 | 12 |
| 私有配置的生产旧worker回退 | 12 | 12 |

每组均覆盖四像素格式及NATIVE/FILE/MEMORY三种传输。保留上轮完整像素/色表、私有GDI位图、INFO不消费、无效参数不消费、Pending未知至EndJob、EOJ和模块引用断言；3个取消流程确认等待中的图像read经合作CANCEL/RELEASE终结，晚到消息不会虚发XFERREADY。完整测试由新客户端驱动，官方DSM二进制未修改。

证据是本次CUA控制台截图的人工转录，见`native-r1-observation.json`和`native-final-observation.json`；不是取回的guest原始日志。已直接观察r2终态JSON、`DSM_EXIT=0`、`RETIRE_EXIT=0`、`EMPTY_DIR_EXIT=0`。`client.txt`和`runtime.txt`留在WinPE RAM中；另设置了`TWAINDSM_LOG`，但未读取/取回该日志，不把它当作已审核的证据。宿主构建/介质摘要不等于在guest另外做过文件哈希核验。

## 交付与未完成范围

生产bound/unbound双架构DS和测试客户端已重新构建。源码隔离重建及摘要见[BUILD.md](BUILD.md)。本轮没有Pi操作，没有将旧Pi结果扩展为这次Win32通知修复的实测。

本次证明官方DSM 2.5.1与当前TWAIN1.9源的这些流程可互操作，不代表全部DSM/第三方应用、全部参数、故障和SDK/UI兼容性。x86原生、完整Windows、真实USB/非敏感实扫、WIA服务、签名/CAT、安装/卸载/升级/回滚及打印/EWS剩余范围继续开放。

恢复官方Windows系统ISO、关闭两个自有命令提示符后，新机仍停在未勾选的EULA页面，Next禁用。原VM仍paused且未操作。完整Windows安装和真实扫描原稿的确认仍未收到。

一手依据：[官方DSM说明](https://github.com/twain/twain-dsm/blob/v2.5.1/TWAIN_DSM/README.txt)、[AddApp身份与发现路径](https://github.com/twain/twain-dsm/blob/v2.5.1/TWAIN_DSM/src/apps.cpp)、[DSM回调与源打开](https://github.com/twain/twain-dsm/blob/v2.5.1/TWAIN_DSM/src/dsm.cpp)。
