# 打印幂运算与显式 gamma 曲线（部分实现）

新增独立 binary64 幂数值内核、原路径的零/无穷/NaN 选择和 gamma 表，并把原生库产生的不可变 Gray8 曲线接入现有渲染/作业流程。**本轮新增功能已在 Pi 实际执行并加载 `.so`；仍未实现原 `_CIpow` 的 ST0 ABI、完整 FPU/CRT 异常环境或完成 P03。Windows、真实打印及整个驱动未验收。**

## 实现与来源

- [print_math_power.c](../../../driver_reimplementation/native/print_math_power.c)明确适配 [Netlib fdlibm e_pow.c](https://netlib.org/fdlibm/e_pow.c)，保留 Sun 2004 许可声明。改用不违反严格别名规则的字读写，删除依赖宿主 sqrt 的快捷分支，定义负指数位移，并内置指数缩放；没有调用宿主 pow/log/exp/sqrt 或 HP 运行库。这是公开算法适配，不是全部原创或 clean-room 声明。
- [print_math.c](../../../driver_reimplementation/native/print_math.c)以 64 位位型传入/返回结果，区分负零、指数整数/奇偶、极点、域错误、溢出和微小结果。NaN 先于零指数，quiet NaN 优先、同类大载荷优先/同载荷优先正号；保留恢复路径 `|x|==1` 对正/负无穷指数的不对称选择。`range` 是本方数值元数据，**不是 x87 硬件状态、errno 或原 CRT handler 返回值**。
- 原 gamma 路径 `0x10014e30` 的条件和公式已还原：gamma 为千分单位，指数是 `1000/gamma`；归一化、幂、乘以末索引、加 0.5 后截断并 clamp。0、1000、>10000 保留 no-op。新接口的 2..65536 个活动样本、完整输入预检及不允许越界值，是显式有界差异；不复现原始非法内存/除零行为。
- [Python 原生绑定](../../../driver_reimplementation/print_math.py)实际加载明确选择的可信匹配架构库，曲线转换为独立的 256 字节不可变对象。[现有 RenderPlan](../../../driver_reimplementation/print_render.py)新增可选 `intensity_table`，在阈值/Bayer4 量化前映射强度，适用于旋转、镜像和行序，保存原始源字节/行 padding；未指定曲线的默认输出保持原规则。新测试已生成带该曲线的实际离线 JBIG/打印作业字节，未发送设备。

许可证随源包提供 `FDLIBM-SUN.txt` 和现有 GPL 全文。Windows DLL 无导入；x86 使用 SSE2，**不能替代原 pre-SSE2 x87 fallback**。当前要求 binary64 round-to-nearest、gradual underflow、关闭 FP contraction，不设置/恢复控制字，也不保留完整硬件状态；运算仍可能置硬件标志，非默认环境与异常语义仍缺。

原 `_CIpow` 的特殊栈约定由 [Microsoft 文档](https://learn.microsoft.com/en-us/cpp/c-runtime-library/cipow?view=msvc-170)说明。原模块 `FUN_100451e0` 的指令也确认 ST0/ST1 输入与栈内 binary64 参数转换；恢复函数 `1004523d` 不能仅凭反编译的普通 C 参数声明等同其真实 ABI。本方只导出 `npm_power`/`npm_gamma` 私有 C 接口，不把它们冒充原导出。

## 验证的含义

| 证据 | 已证明的范围 | 未证明的范围 |
|---|---|---|
| 8,120 组 256/512-bit mpmath 对照 | 两种参考精度舍入结果一致；新内核观测最大 1 ULP，阈值 2 ULP；含极小/极大、幂二、近 1 和大指数 | 不是全输入正确舍入定理或原 x87 位级等价 |
| 所获代码的受限 CPU 执行 | 361 组选择矩阵中 281 组特殊值逐位一致；原默认全局配置下 33 张表、48,048 个整数结果一致 | 不是 Windows 加载；特殊值矩阵使用模块既有旁路标志=1，未执行原 CRT 错误处理 |
| 本机完整相关回归 | 32 个 unittest 方法；原生优化/ASan/UBSan 各 7,220 数值向量，真实库绑定/曲线作业，以及默认渲染/公共 JBIG 作业与回解对照 | Python 解释器和 ctypes 全进程未作 sanitizer；没有物理纸面验收 |
| 当前 Pi ARMv6/32-bit | GCC O0/O2 两个 C 程序各 7,581 组向量与当前本机结果逐字节一致；两个自检；实际生成并加载本轮 `.so`，27 个绑定/渲染方法通过 | 不是 Windows 或打印/扫描设备执行 |
| Windows x86/x64 | 四个 PE 的结构、私有调用约定/结果布局、导出、无宿主数学依赖和从纯源码逐字节复建 | Windows PE 执行仍为 0；没有注册、安装、原 `_CIpow` 或真实 FPU 环境验收 |

Pi 普通 uid1000 的 10 条命令全部 wait 0，主 SSH wait 0（31.085 秒）、stderr 为空。另一次只读 SSH 收集两个实际 ELF 及实际已加载的共享库，收集不再次执行。来源、产物和源码见最终核对清单；没有 root、USB、服务更改、用户文档或新物理打印。

**模拟器限制已查明，不能把其数值误差归因于原驱动。** 初次矩阵发现有限值差异后，核对 [Unicorn 2.1.4 的实现](https://raw.githubusercontent.com/unicorn-engine/unicorn/2.1.4/qemu/target/i386/fpu_helper.c)：FYL2X 把输入降为 host double 后调用 log；F2XM1 也用 host double pow。最终保留的 21 组有限值差异只是模拟观察，不是物理 x87 差异证明。33 张整数表相同同样仅限这些输入与该模拟器；物理 x87/原 CRT 完整差分仍开放，不据此关闭 P03。

## 交付和未完成项

本阶段纯源码、构建命令和使用方法见 [BUILD.md](BUILD.md)；[23 项纯源码 ZIP](delivery/m1136-print-math-source.zip) 为 44,716 字节，SHA256 `63335207e4d56381e93c860dd8f0e478a5ca4397aebc241125e2250751bf7b43`，详见 [源码复建清单](source-rebuild-result.json)。包内源码可独立重建四个 PE 且逐字节一致，并在不含原厂材料的新目录通过 29 个自包含方法。源包没有 Windows/HP 二进制、反编译材料、模拟器源码、凭据、文档或 VM 介质。

新的 `probe-media-v5.iso` 保留此前 37 个入口并新增两架构数学探针，共 39 个入口、126 文件。介质 14,264,320 字节，SHA256 `c4c8595a837640838e10259f7223defb08bc6b80cc52dce1b779723f97871da0`，见 [介质清单](probe-media-v5-image.json)；未挂载或执行。原 VM 与待答恢复选择未改变。

开发失败保留：首次生成器将注释中的 sqrt 误当残留调用而拒绝写出，后收紧检查；原 fdlibm 的 signed/unsigned 比较经显式无符号移位修正。原生曲线测试把 gamma=1000 no-op 误当应用；Python 首版把 ctypes DWORD 数组直接转 bytes 得到 1024 字节，集成测试拦下后改为逐样本 256 字节。CPU allowlist 初版在已取得的纯数值 `__fpclass` 边界停下，审查 `__frnd`/分类器后才扩大范围。首轮 Windows 缺编译器 `_fltused` 标记，添加仅 Windows 的标准标记后成功；不引入 CRT 初始化或假装保留 FPU 状态。

尚缺原 x87 调用/环境/错误处理、SSE 变体/原渲染完整管线、完整颜色表和文档/参数映射、更多实际纸面与异常恢复；独立扫描成图、Windows 运行/内核/安装、SDK/UI/旧系统和完整发行验收均继续开放。
