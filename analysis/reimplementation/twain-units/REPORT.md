# TWAIN 六单位协商与原始区域换算增量

本轮功能和以下离线/ARM 验证通过；**整个驱动仍未完成，S05/S06 不关闭**。
未新增物理扫描、打印或 Windows PE 执行。没有接触未知台面内容，也没有
强制停止、恢复或修改等待用户答复的 Windows 测试机。

## 实现和原始依据

参考已取得的 `English/ScanDriver/M1130.ds`，SHA256
`da1d5d74d3bde07df85f4fe6792520712b8414766aed06e982914663d4671253`。
[原始来源](original-source.json)、[指令](original-units.asm)及
[常量原始字节](original-constants.json)保留在本目录。单位常量和容器布局另见
[已固定的 TWAIN 1.9 公共头](../../reference-source/twain-contract-20261126/twain-1.9.h)。
未把标准定义当成原实现的实际行为。

共享核心新增私有 units 状态，OPENDS/RESET 默认 inches 0；packed 公共 ABI 不变。
ICAP_UNITS 支持六值枚举和 ONEVALUE，GETCURRENT/GETDEFAULT/RESET/QUERYSUPPORT；
枚举元素保持原 TWTY_INT16，ONEVALUE SET 按原路径忽略 ItemType、使用低 16 位。
枚举 SET 接受原 8/16 位有/无符号元素，保留 8 位符号扩展，校验完整 count/current
及原 40 字节上限；不复刻原越界读取。输入句柄由调用者所有，锁定/失败/释放按原核心
所有权契约处理。未新增任意无效指针的异常隔离或全局内存大小检查。

物理尺寸查询覆盖六种单位，平板 8.5×11.69 英寸；pixels 随当前 DPI 换算。
原 ImageLayout 使用不同映射，已明确保留：

| 单位 | 物理尺寸每英寸 | 区域 GET 每英寸 | 区域 SET 每单位转 mils |
|---|---:|---:|---:|
| inches 0 | 1 | 1 | 1000 |
| cm 1 | 2.54 | 2.54 | 1000/2.54 |
| picas 2 | 6 | 72 | 1000/72 |
| points 3 | 72 | 当前 DPI | **100/当前 DPI** |
| twips 4 | 1440 | 精确零 FIX | 零，导致矩形拒绝 |
| pixels 5 | 当前 DPI | 精确零 FIX | 零，导致矩形拒绝 |

points 的 GET→SET 会把区域缩小十倍。原 SET 的 `0x100174e5` 引用
`0x10058ee0`，实存 binary64 **100.0**，不是其他分支使用的 1000.0；
这不是推测的反编译类型问题。GETDEFAULT/RESET 仍忽略 units 返回 DPI 缩放的
全幅 frame，RESET 不修改已存 ROI；非法 SET 回填当前单位的全幅并保留已存 ROI。
非负 FloatToFix 的额外分数 LSB、负小值截断及物理 mils 到扫描请求的换算均保留。
不把 points/picas 的原异常宣传成标准单位互换能力。

未绑定 Windows 前端也启用同一个设置层，默认从旧 Gray150/MEMORY2 变成
**RGB150/NATIVE0**，与绑定前端一致；它仍无采集回调，ENABLEDS 返回 NODS。
直接诊断客户端新增六值容器、ONEVALUE、忽略类型的 SET、cm 物理尺寸及 RESET 检查。
绑定前端继续使用共享核心，本轮未修改 USB/采集所有者或安装配置。

显式 GET ONEVALUE 会被遵从，未指定时默认枚举。原先按应用身份选择容器的启发式
尚未实现；其余能力的完整容器/错误/state 支持也没有在本轮补齐。固定快照 provider
保持旧的只读 inches 行为。分辨率本身仍为原 DPI 值，不随 units 缩放。

## 实际验证

- [本机最终记录](host-final.json)：13 项方法通过，含新 12 组 C 场景的优化与
  ASan/UBSan、既有核心/设置/DIB/FILE 回归和数学参考；两种构建各包含
  46,760 个 top mil 遍历，points 验证十倍不对称及上边界拒绝。
- [独立算术/受限 CPU 对照](reference-results.json)：491,022 个 GET、97,608 个
  SET 和 84 个物理值，共 **588,714** 个 Python 整数有理数检查；另有
  **30,631** 个原始代码模拟结果一致，分为 4,620 GET、25,927 数值 SET、84 物理值。
  模拟只允许指定算术函数，唯一替换为两处已知 logger 的 no-op；不替换数学。
  Unicorn 2.1.4 使用显式控制字 0x27f，不调用 Windows loader/imports，**不能据此
  声称真实 x87/FPU/Windows 验收**。
- [当前 Pi 结果](pi-native/result.json)：uid 1000、ARMv6/32 位，26 条命令 wait 0；
  units O0/O2、core/settings/native O2 共五次各 12 组，另有 15 个 fake FILE 场景。
  [实际 SSH receipt](pi-native/ssh-result.json) wait 0，168.310 秒，stderr 0 字节。
  六个真实 ARM ELF 已取回并核验摘要；只有合成快照与 fake 文件 API，无 sudo、
  USB、服务修改或用户文档访问。编译过程较长时另做了
  [只读进度观察](pi-observation/ssh-result.json)，不是重跑或终止。
- [Windows 构建](windows-results.json)及[结构检查](pe-audits.json)：四个 DS 和两个
  诊断 EXE，x86/x64 全部交叉编译成功，DS_Entry@1；x64 展开表分别为
  capture 43、unbound 16、client 3 条。**没有执行或注册**。
- [纯源码重建](source-rebuild-result.json)：47 个文件的 ZIP，独立提取后 13 项方法
  通过，六 PE 与本轮构建逐字节相同。源码包没有原厂或已编译二进制。

构建产物大小如下；完整摘要以 PE 审计文件为准。

| 产物 | x86 字节 | x64 字节 |
|---|---:|---:|
| 未绑定 DS | 17408 | 17920 |
| 直接诊断客户端 | 5120 | 5632 |
| 绑定采集 DS | 35840 | 37888 |

## 保留的失败和修正

初始 13 项本机检查通过，但最早测试与实现共同误用了 points SET 的 1000 比例。
[初始原代码对照](initial-reference-run.stderr)明确失败，随后核实原常量是 100.0
并修正源码；不能把初始通过当成兼容证明。初次修正后的 C 断言又遗漏了
最后五个 top mil 被舍入到新 bottom 的无效矩形，
[失败记录](host-asymmetry-initial.stderr)及对应 fixture 均保留；调整边界期望后最终通过。
[初始 Windows 产物](windows-initial/)为修正前版本，不应替代本轮 final 目录。

## 交付与完整目标

[源码包](delivery/m1136-twain-units-source.zip)：73436 字节，SHA256
`9f07cb32e36ac7e3c9df45dd4446e4498c8080675d835eaa3a1d010ee45aa0ea`。
[构建说明](BUILD.md)区分未绑定诊断客户端与可采集变体，不默认运行后者。
代码为 GPL-2.0-or-later，附完整许可；本项目有反编译参考，不标作 clean-room。

仍缺真实 Windows/DSM/完整界面、完整能力与状态/错误、多设备/并发/恢复、BW1/
palette/插值/共享模型 ADF、独立真实扫描图像，以及打印/内核/SDK/安装/旧系统等
全范围门槛。六单位子项和本轮合成数据通过不等于整个驱动完成。历史证据保持不变，
后续按完整验收矩阵继续推进。
