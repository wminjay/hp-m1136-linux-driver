# 三格式扫描放大、转换与跨行抖动组件

原线性 Gray8、固定黑白 BW1 和 RGB24 的放大像素路径已有独立 C 实现，包含原转换器的整数权重、BGR 中间通道、mode1 跨行误差和首行复制语义。**尚未接入物理采集，没有开放新 TWAIN DPI；没有完成整个 SDK、S05/S06 或完整驱动。**

从 `twain-resample/current-source-pins.json` 的 517 项输入开始，七项原文件修改前保存快照；新增 color 头/源码与 C/Python 专项四项。既有 510 项输入保持一致，当前源索引 521 项。公开 TWAIN 打包结构与不可变采集请求没有改变，原 raw `tw_cubic_*` 算术接口保持既有行为。

## 实现与原路径

`twain_color.h/.c` 新增四种行转换和固定黑白 mode1 抖动的 size/init/row API。`twain_resample.h/.c` 增加 scan output/workspace/整图接口，复用已有样条内核。RGB/Gray/BW 来源按实际源行读取，统一进入 BGR24 三通道插值，输出再恢复原格式。RGB 输入/输出是独立核心的 canonical RGB，内部交换与原 `L_ConvertBufferExt` 的 BGR 工作通道一致。

| 动作 | 实际语义 |
|---|---|
| Gray→BGR24 | 每个强度复制到三通道；不能用原 scalar 样条替代三通道异常回代 |
| BW1→BGR24 | MSB-first，0 为黑/1 为白，忽略源尾位和行填充 |
| BGR24→Gray | **(B+5G+2R+4)/8**，整数截断；不是常见浮点 luminance 近似 |
| RGB↔BGR | 交换第一/第三字节；原样条回代顺序使通道位置有可观察影响 |
| BW 输出量化 | 固定黑白 palette2；对已修正并 clamp 的 RGB 用 `(2R+5G+B+4)>>10` 选择 0/1 |
| mode1 跨行误差 | 三个独立有符号数组；邻接权重 7/5/3/1，**除 16 向零截断**；按原覆盖/累加顺序保留边界槽 |
| 首行重复 | 样条放大的第一输出行重复时复制**已经转换/抖动的行**，不额外推进抖动状态 |
| BW 容器 | 输出四字节对齐行，尾位和 padding 为零；原未定义填充不计入像素比较 |

行转换支持精确原地操作，其余部分重叠拒绝。抖动 state 为调用者自有 opaque 缓冲，init 后同宽连续 row；校验 header、行数和误差边界，最多 65535 行。整图 source/destination/workspace/descriptor 不得重叠。所有维度/容量/对齐/重叠检查先于工作区和输出写入；无分配、I/O、全局可变图像状态、隐式重置或缓冲所有权转移。非空指针仍必须是调用者有效存储，不提供任意指针探测或 SEH。

## 原代码执行与比对范围

材料 `extracted/support/ltkrn15u.dll`，SHA-256 `4eed2333beb66899129f23843c7fd95adc6360b5b9aeabab9730e588c5467c5b`。原 `1001d150/1001cdb0` 及 0/1/24 位转换分支、`1005cb80` 抖动初始化、`10059e20` 行抖动、stop/free、样条及整图放大数值循环均在登记范围内解释执行；单次调用有指令/时间上限，越界执行停止。

- **144 份原行转换向量**，独立 C 的分离输出和精确原地两条路线各执行一次，共 **288 次独立转换调用**；不要把该计数误读为 288 份独立原向量。
- **275 行**原 mode1 抖动，与独立状态连续对照，7,550 像素，含 127/128、随机 RGB、多个宽度及负误差向零截断。
- **180 份**原整图（BW/Gray/RGB 各 60），共 117,369 像素；包含 1/2/3/4/16 等倍数、非等倍目标、首行/列复制、源填充和窄图。对照转换与抖动**真实指令**，不再将转换当 identity stub。

原分配/释放仅用登记的 fixture 内存模拟；位图锁/行存取/状态通知/最终 bookkeeping 仍为 fixture。线性灰度识别和固定黑白 palette 由 fixture 明确提供，其他 palette 不在这些结论内。默认读取函数实际执行；TlsGetValue 被隔离 TLS 块代替，其默认值取自原映像。没有 Windows PE OS 加载、DLL 初始化或真正 Windows TLS/图像 API。

| 取回的原/独立向量 | 字节 | SHA-256 |
|---|---:|---|
| conversion | 10090 | 39fb92253dc1664989aff22dd232d9e34903e2fab260bc31e21075b39cf50ba0 |
| dither | 1075 | 7d131d890e1eaae34bbae4efc553ba204e6af03738a33761604d50c5ebd13ce8 |
| scan | 161538 | 6b704d63f525af1d634f357eced272530ecc47bbb101b2a9549ec01559b1af5f |

BW 向量只比较逻辑位，屏蔽未定义尾位，原行 padding 不比较；独立输出额外验证为零。RGB/Gray 比较逻辑字节。`original_model.py`、`original-selected.c/.asm` 和 `reference-setup-notes.json` 记录边界与替代项。初始 RGB-only harness 没有解析 TLS 导入而停在未映射地址；补充 fixture 后执行原 getter，没有将该停机误判为驱动行为。

## 本机、当前 Pi 与两架构代码

**六项本机方法**通过：新组件优化/ASan+UBSan、**27 份**三格式图像经既有 DIB 编码后由 Pillow 独立解码；以及旧 raw 内核三项回归和 24 份原有图像。C 专项十二组包含固定原向量、精确原地、跨行状态、首行复制、尾位/填充、输入保持、预算、错误重叠、损坏 context 与行数上限。首轮 C fixture 将 const 图像地址放进 mutable lease 字段而在 Werror 下失败，已改 NULL lease；不是生产算法改动。

当前 Pi uid1000、ARMv6/32 位，目录 `/home/jamie/m1136-driver-builds/twain-resample-color-20261127-123659-0d7b6b`；七条子命令全部 wait0/stderr0，SSH wait0/stderr0，耗时 67.289 秒：新组件 O0/O2、旧 raw O2 构建执行和共享库构建。

`.so` **实际由 ctypes 加载**，执行相同 144+144 转换、275 状态行和 180 图；三份向量已通过 SSH 取回并与原文件逐字节相同。输入保持与 BW padding 也在远端检查。只读写该新建测试目录，不含 sudo、实际 USB、服务、文档或 VM 操作。

| 当前 Pi ELF | 字节 | SHA-256 |
|---|---:|---|
| color-O0 | 30312 | e0e501cfd37511a52b94e1d63b7478f860875b648556d326bd73d0599c686d9b |
| color-O2 | 26300 | 3956a929fac25dd593a4e5e174d107affe4f5d6e4059f7ef366325836f036c0f |
| resample-O2 | 26424 | 00ba469b96e7edb62be7729411c58f876ae74cf72b42358068ee09ad9cd8ef0b |
| libtwain_resample_color.so | 17040 | 1a8fceb071b20e81c197018ba20be4f4c4006d39108440d917e46146cfbcd792 |

两个数值 DLL 均无导入/初始化入口，十四个独立 C 导出；x86 使用 x87、2,945 条已解码指令无 SSE 操作数，x64 有 15 条 unwind。各自纯数学代码在 CPU 模拟中重放 180 图，合计 360，得到相同 scan 向量并保留源/边界哨兵。**没有在 Windows 执行，未验证 Windows 加载或原 SDK ABI/系统行为**；当前 x87 CW027f/default MXCSR 也不代表全部硬件/FPU 模式。

| 数值 DLL | 字节 | SHA-256 |
|---|---:|---|
| x86 | 12800 | edebf64b1b244f312a6ac69a9408b8512eed5f5c1c47c3ea4651dae7f9893d47 |
| x64 | 18944 | 561c6b978ac4efb6c5640d391924058b4810476eb362bd46ec2455d025f48664 |

## 源码交付与后续要求

源码包：[m1136-scan-color-source.zip](delivery/m1136-scan-color-source.zip)，**68 文件、120,896 字节**，SHA-256 **`028f17dfc3a6daf7182f67dfc2940c93a869c93955400ee6fa45d36562e7fb80`**。GPL-2.0-or-later。包内源码独立重建两份新数值 DLL 和六份既有 TWAIN PE，逐字节相同；后六份仍是既有采集版本，未因数值组件新增而声称获得高 DPI。**34 项**隔离方法通过。包不含原 SDK、生成 PE/ELF、凭据或真实图像，构建/调用约定见 BUILD.md。

下一步必须接入 11 档 DPI 的硬件采集上限、输出/工作区预算、不可变请求及**观测到的**行列尺寸，再把该 helper 接到真正 producer 和三种传输。当前 capture 源码与能力列表没有变化，不把可处理 16 倍合成图像写成驱动已能扫描 19200 DPI。

palette 彩色、其他位深/抖动方式、缩小、其他编辑/预览、与亮度等完整原链路组合、原 SDK/C++ ABI/所有错误和回调继续开放。不等目标尺寸的算法测试也不能关闭不等 X/Y TWAIN 采集语义。原失效指针、分配器失败与未定义填充不复现，独立 API 的有界错误处理不是原 ABI 兼容证明。

本轮没有真实 START/图像、Windows 执行/安装、USB/服务变更或 VM 操作。完整独立扫描、Windows spooler/WIA/内核/加载与旧平台、SDK/UI/本地化、安装升级卸载回滚和整个驱动目标继续 active。
