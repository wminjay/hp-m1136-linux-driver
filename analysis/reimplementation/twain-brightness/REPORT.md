# TWAIN 三模式亮度协商与图像处理增量

亮度 -1000…1000 已从 TWAIN 容器进入不可变采集请求，并接入 Gray、RGB、BW 的现有
NATIVE/MEMORY/FILE 链路。本轮代码/合成验证通过；**完整驱动仍未完成，S05/S06 不关闭**。
未执行真实扫描、打印、Windows PE 或 VM 操作，未读取未知台面内容。

## 原始行为与实现

参考[已取得的两个二进制及摘要](original-sources.json)：M1130.ds 与 Ltimgutl15u.dll。
本目录 `*-selected.asm` 保存相关指令，[capability-evidence.json](capability-evidence.json)
保存 GET/GETCURRENT/GETDEFAULT/RESET 的来源位置。未修改原厂材料，不把反编译参考
标成 clean-room。

[LEADTOOLS 15 官方接口](https://www.leadtools.com/help/leadtools/v15/main/api/dllref/l_changebitmapintensity.htm)
说明亮度范围和作用方向；精确算法依据本次取得的指令，不能仅凭接口名称推断。

| 像素及传输 | 实际处理 |
|---|---|
| Gray MEMORY | 把亮度从 -1000…1000 映射至 **-128…128**，负数截断、正数 half-up，再对每像素饱和相加 |
| Gray NATIVE/FILE，RGB 全部传输 | SDK LUT 偏移 `trunc((255*b+500)/1000)`，逐分量饱和相加 |
| BW 全部传输 | 阈值 `255-round((b+1000)*255/2000)`，Gray8 值大于等于阈值时为白 |

Gray MEMORY 的 `0x100072f1`/`0x100072f6` 实际 push ±128；不是 ±255。
SDK LUT `0x1000ee40` 的整数乘加/除法保留负数舍入偏差：b=-1000 时偏移 **-254**，
b=-4 时为 **0**。Gray MEMORY 在 -1000 时偏移 -128。BW 默认 b=0 阈值仍为 127，
-1000 时阈值 255，1000 时阈值 0。没有把三条路径合并成一个近似算法。

共享核心增加 ICAP_BRIGHTNESS，配置前端共 16 项能力，启用 FILE 后 17 项；固定快照
provider 保持原 10 项。容器刻意保留原规则：

- ONEVALUE SET 忽略 ItemType，读取完整有符号 32 位 Item；不是对低 16 位自动扩展。
  因此 raw DWORD 65535 不能作为 -1，0xffffffff 可以。
- ENUMERATION SET 接受 8/16 位类型，均按原路径进行有符号解释；校验 count/current
  和原 40 字节上限，拒绝这些数量/索引越界。不支持虚构的 RANGE SET。
- 返回 ONEVALUE 的 ItemType 为原 UINT16，但负值 Item 按 32 位符号扩展。
  GETDEFAULT 返回**当前值**，RESET 在 state 4 写零；分配返回容器失败时，已完成的
  RESET 不回滚。SET/RESET 的状态限制和调用者拥有输入句柄的规则保留。

内部请求附加 brightness/xfer_mech 快照，原公开 TWAIN packed 结构不变。设置在设备
发现/打开前校验，处理在采集成功、RELEASE/设备关闭之后、发布不可变页面之前进行。
Gray/RGB 只改变有效像素，保留行 padding；支持精确原地或独立输出，拒绝局部重叠，
所有参数检查在写输出之前完成。BW 继续使用既有位打包和四字节行布局。
旧的分配/失败隔离/释放策略保留，没有增加硬件亮度控制写入。

## 取得的验证

- [本机首轮完整检查](host-initial.json)：**24 项方法**全部通过，含优化与 ASan/UBSan。
  加入原始向量输出模式后，[4 项亮度方法补测](host-final-brightness.json)及下述
  24 项纯源码隔离检查再次通过。C fixture 有 12 组，覆盖全部 2001 个协商值、无效
  DWORD、8/16 位枚举、失败锁定/分配、RESET 顺序、状态限制、请求快照、重开默认值、
  原地/独立输出与 padding。
- Python 独立整数参考覆盖三种像素×三种传输×2001 亮度×256 强度，
  **4,610,304 个字节结果一致**；新增 **84 份亮度 DIB/BMP** 经 Pillow 独立解码验证
  像素/方向，含灰度两条不同路径、彩色、端点和负数舍入偏差。此前 BW/Gray/RGB、
  容器/区域、DIB/FILE 等回归也通过。
- [受限原始代码对照](original-reference-results.json)：**2,561,280 个像素结果一致**。
  实际执行 SDK LUT 构造 2001 次，唯一替代是分配 256 项表的已知 helper；停止在调用
  remap 之前，未冒充完整 SDK 运行。另执行原 interpolation/ftol 算术，在控制字
  0x27f 与 0x37f 下共 8004 次，核对 Gray MEMORY 偏移和 BW 阈值。
  无外部导入/系统 PE loader；不声称真实 Windows/x87/FPU/CRT 验收。
- [当前 Pi](pi-native/result.json)：普通 uid 1000、ARMv6/32 位，**33 条命令 wait 0**。
  亮度 C fixture O0/O2 各 12 组，两个完整数值输出各 **1,536,768 字节**，与本次原始
  代码取得的三类表及本机输出字节长度、SHA256 一致；另有 BW 10 组回归与实际绑定 C 栈的
  **24 个 fake Win32/USB 场景**。新增场景覆盖 Gray MEMORY 正负端点、Gray NATIVE、
  RGB FILE、RGB MEMORY 负数偏差以及 BW 两端阈值。
  [SSH receipt](pi-native/ssh-result.json) wait 0，156.336 秒，stderr 0 字节；四个 ARM ELF
  已取回。没有 sudo、真实 USB、服务、用户文档、Windows 或 VM 动作。
- [Windows 构建](windows-results.json)和[结构检查](pe-audits.json)：四 DS/两客户端
  的 x86/x64 均编译通过，DS_Entry ordinal 1。x64 capture/unbound/client 分别有
  48/21/3 条展开记录。客户端未运行，未注册或安装任何驱动。
- [纯源码重建](source-rebuild-result.json)：**55 文件**提取后 **24 项方法**通过，
  六个 PE 与本轮构建逐字节相同，没有混入已编译或原厂二进制。

| 产物 | x86 字节 | x64 字节 |
|---|---:|---:|
| 未绑定 DS | 20992 | 20480 |
| 诊断客户端 | 5120 | 5632 |
| 绑定采集 DS | 38912 | 40448 |

## 交付与尚未关闭的目标

[源码 ZIP](delivery/m1136-twain-brightness-source.zip)：95193 字节，SHA256
`c00470da3a2a0680b0f0023ba954f0117685db47c8a2ecf923a79c92dc332bba`。
源码为 GPL-2.0-or-later，附 COPYING；[BUILD.md](BUILD.md)说明依赖与两类 DS 的运行区别。

本轮亮度的有效像素结果通过，不代表完整图像编辑、预览/UI、palette/缩放/插值、
所有能力/默认值/状态/错误、DSM、多设备/并发/异步取消/恢复均已实现。
此前发现的 units ONEVALUE 类型及默认行为差异仍在矩阵，未改写旧阶段证据。
独立真实扫描图像、Windows/spooler/WIA/SDK/旧平台、安装/卸载/签名/回滚等仍缺。
当前只是完整驱动目标的一项已验证增量，不作为整套原厂驱动替代品验收。
