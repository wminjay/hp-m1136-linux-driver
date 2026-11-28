# TWAIN 单位容器、当前默认值和进程名兼容修正

此前单位换算验证没有覆盖全部容器行为，本轮修正已确认的差异，接入两个 Windows
前端，并补上物理尺寸 RESET。以下源码/模型/ARM 验证通过；**整个驱动仍未完成，S06
不关闭**。未扫描未知台面内容，未执行 Windows、注册/安装驱动或修改等待答复的 VM。

## 原始依据和实现

[原始二进制摘要/函数范围](original-source.json)及[指令](original-selected.asm)来自已取得的
M1130.ds，SHA256 `da1d5d74d3bde07df85f4fe6792520712b8414766aed06e982914663d4671253`。
[分派证据](dispatch-evidence.json)确认 GET、GETCURRENT、GETDEFAULT 都调用同一个
`0x10018690`；RESET 先初始化单位再调用它。没有改写先前已归档的结果。

- **枚举为 INT16，单值为 UINT16**。六个枚举值/索引仍是 0…5；ONEVALUE 不再错误地
  返回 INT16。GETDEFAULT 保留当前单位/CurrentIndex，枚举 DefaultIndex 仍为 0。
- 显式请求 ENUMERATION4 或 ONEVALUE5 时总是遵从。其他请求值走进程名路由，
  不是一律枚举：普通应用选 ONEVALUE；原七个大小写无关的可执行文件 stem 前缀
  `winword/excel/infopath/msaccess/mspub/outlook/powerpnt` 选枚举。
  **前缀匹配**包含 `WINWORD-preview.exe`，不匹配仅目录名带 winword 的普通程序。
- 同样的容器选择适用于 GETCURRENT、GETDEFAULT 和 RESET；不再只处理 GET。
  RESET 在分配返回容器前写 inches0，分配失败也保留这个已发生的重置。
- 物理宽/高 RESET 在 state4 返回当前 FIX32，不再错误返回 CAPBADOPERATION，且不改
  单位。保留现有本方 QUERYSUPPORT 扩展并把 RESET 计入 mask61；**不把这个扩展当成
  已核验的原包 QuerySupport 语义**。

两个前端在有效 owner 发起未指定容器的单位读取时，实际调用 GetModuleHandleW /
GetModuleFileNameW，再进行有界 UTF-16 stem 解析。显式容器、foreign owner、无效状态
和已隔离 source 不做该查询。相关 Win32 返回长度/截断规则见
[Microsoft 官方接口文档](https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-getmodulefilenamew)。
路径失败或返回长度达到 260 时确定性回退 ONEVALUE；不复制原失败路径可能使用未初始化
缓冲的行为。当前匹配对应原 CRT **默认 C locale**，不是所有 locale 的等价实现。

原单位换算、points 十倍不对称、twips/pixels 区域不支持、布局 RESET、亮度/黑白处理
保持原有实现。公开 packed TWAIN 结构未改，新增选择字段只在私有 source 内。
固定 snapshot provider 保持旧的只读 inches/ONEVALUE 行为。

## 验证范围

- [本机最终检查](host-final.json)：**24 项方法**通过，含新 C fixture 的优化和
  ASan/UBSan。10 组新场景包含七种前缀/误匹配、失败/长路径、四类读取、显式容器优先、
  RESET 分配/锁定失败、状态/owner、物理尺寸 RESET 和固定 provider；既有亮度/黑白/
  布局/FILE/DIB/采集回归同时通过。
- [原代码对照](original-reference-results.json)：**1,000 个路径**的选择一致；取得
  原 getter **2,880 次**构造参数，比较本方 GET/GETCURRENT/GETDEFAULT 的
  **8,640 份容器描述**，类型/长度/值/索引/六个枚举元素均相同。
  受限 Unicorn 2.1.4 实际执行原选择器及 `_wsplitpath_s/_wcsncpy_s/__wcsnicmp` 的
  默认 C-locale 代码、实际 cookie 检查；只模拟两个模块名 API，并对已知 logger no-op。
  在原容器构造入口停止，**没有执行其 GlobalAlloc 或系统 PE loader**，不作 Windows
  native 运行或任意无效句柄/异常隔离的证明。
- [当前 Pi 结果](pi-native/result.json)：普通 uid1000、ARMv6/32 位，**37 条命令 wait0**。
  新 fixture O0/O2 各 10 组，既有单位 12 组，以及实际绑定 C 栈的 **29 个 fake API
  场景**；新增五个前端场景核验普通/Office、失败/截断、显式优先和 foreign owner，
  这些新单位场景在设备打开前结束。另在 Pi **实际加载本轮 `.so`**，完成同样
  1,000 路径/8,640 容器比较。
  [SSH receipt](pi-native/ssh-result.json) wait0，197.429 秒，stderr0 字节；五 ELF 已取回。
  [只读取回的向量](pi-vector-collection/result.json)另有独立 receipt；2000 字节选择结果和
  276480 字节容器帧与原代码取得的字节一致。无 sudo、真实 USB、服务或用户文档访问。
- [Windows 构建](windows-results.json)及[结构检查](pe-audits.json)：四 DS、两客户端
  的 x86/x64 均通过，DS_Entry ordinal1。两个 DS 都有模块名 API 导入，x64 capture /
  unbound / client 的展开记录分别为 49/22/3。**没有执行 PE 或 DSM 注册**。
- [纯源码重建](source-rebuild-result.json)：**57 个文件**提取后 **26 项方法**通过，
  六个 PE 与本轮产物逐字节一致；包含旧的独立图像解码回归，包内无原厂或已编译二进制。

| 产物 | x86 字节 | x64 字节 |
|---|---:|---:|
| 未绑定 DS | 23552 | 21504 |
| 诊断客户端 | 5120 | 5632 |
| 绑定采集 DS | 41984 | 41472 |

## 保留的问题与完整目标

初次 x86 构建因栈数组 `{0}` 初始化引入 `_memset`，无 CRT 链接失败；
[初始构建记录](windows-initial-results.json)及 `windows-initial/` 保留。已移除不必要初始化，
只读取 API 成功返回的有界字符范围；0/截断长度不读取缓冲。最终两架构及源码复建通过，
没有靠引入 CRT 隐藏依赖或跳过构建解决。

本轮没有把其余能力当前/默认/RESET 全部改成原枚举行为；分辨率 RESET、物理 pixel
尺寸缓存、完整 QuerySupport/状态/错误、CRT locale 变体仍需补齐。完整 DSM/UI、多设备/
并发/异步取消/恢复、独立真实扫描图像，以及 Windows/spooler/WIA/SDK、旧平台、安装/
卸载/签名/回滚等全范围要求继续开放。

[源码 ZIP](delivery/m1136-twain-unit-compat-source.zip)：99718 字节，SHA256
`7cb5ecbb6f75803e17b32175465bdad80d94136257b2f04f8ad276f7633c9fac`。
对应源码为 GPL-2.0-or-later，附 COPYING；[BUILD.md](BUILD.md)列出依赖及未绑定/物理采集
两类 DS 的区别。它是完整目标的修正增量，不是整套原厂驱动的完成交付。
