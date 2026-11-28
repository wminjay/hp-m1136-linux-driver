# 锐化后续工作

当前已实现原始 RGB24/Gray8 及色表感知的 BW1/Index8 锐化，尚未接入驱动。最新结果见 INDEXED-CHECKPOINT.md、indexed-checkpoint.json 和 indexed-source-pins.json（644 项）。MODULE-CHECKPOINT.md（638 项）是前一模块版本。饱和度候选及其 2,801 项证据保持不变。

实际 SDK 对照已覆盖 562 例、26 类色表；原位/独立输出、填充、黑白尾位、短彩色表、保留标志和两种颜色顺序通过。短 8 位色表的 IsGrayScaleBitmap 无条件返回 class3，包括彩色表，因此先按 `(B+5G+2R+4)/8` 读灰度，滤波后仍按原彩色表做 RGB 抖动；不能改成直接 RGB 滤波，也不能把目标表换成灰度表。6 例另验证了短表之外的索引读取零槽。线性 256 灰度（忽略 flags）直接滤波索引；其他表重建颜色并回写原表。

原 3×3 核的参数分母为 999，负级别邻点 1、中心 `1+floor(71*(level+1000)/999)`，正级别邻点 -1、中心 `9+floor(71*(1000-level)/999)`。级别零不处理。两个原始行的工作区用于原始 RGB/灰度；色表路径使用四条颜色行及抖动状态，无整帧 RGB 分配。现有 sh_filter_row 支持流式复用。

probe_image_process.py、verify_indexed.py 是本轮参考版本，不再改写；精确输入代码已复制到 indexed-reference-20261128-024955-651e01/archived-sources。它们实际执行三个 SDK 模块的转换、ImageProcess、行读写与抖动，堆、TLS、单线程锁、整图 clip、无状态回调为 fixture；仅加载给定 SDK，ntdll/unicows 缺席。SDK 线程缓存 636/4096 字节保留，完整 DLL 初始化/卸载、CRT/SDK ABI 与 Windows 仍未证明。后续需要新能力时以新参考类继承，不改冻结版本。

位图真实数据指针位于 +0x08，Flags=3 表示已分配/内存；+0x1c/+0x20 为行偏移/行号缓存，初始零。L_UnlockBitmap 有两个参数。GlobalAlloc 的句柄与数据指针分离并跟踪锁；分配额外保护区必须计入对齐，否则整页分配会与下次分配的保护区重叠。

## 下一步：完整有序流水线

geometry-order-results.json 已实际调用公开 ReverseBitmap 与 SharpenBitmap：8 例中 7 例交换顺序后像素不同。现 capture_win32 先 ec_rgb/ec_palette，后统一 orientation；这种架构不能直接加入索引锐化。应先建立统一流水线，再接线。

- 按记录逐项执行 kind1（镜像）、3（锐化）、4（对比度）、5（旋转）、10（饱和度）。保留重复记录及饱和度显式零。原 Apply 的 case1 不检查记录值；不能只按 te_get 的首个非默认项折叠整个操作列表。保留 te_get/te_set 本身已有的原版语义。
- 反相、通道、亮度及输出缩放属于原 Apply 前处理。kind6 当前非默认仍不支持；后续应按原前处理位置实现，不应放进有序循环。保持旧标量对比度经 ec_records 归一化。
- 先规划每个中间方向的尺寸、stride、bytes、最大输出容量和空间滤波工作区。方向使用独立帧做 ping-pong，最终结果落在调用方输出，不能让返回页指向即将释放的工作区。64MB 页与 16KB 行预算继续校验，非法参数和容量错误在写入前拒绝。
- capture 需替换当前颜色块加最终方向块，接同一个有序执行器。预览从独立保留原图重算；旧 spe_options 的 x86 16/x64 24 字节 ABI 可保留，通过新增带工作区接口调用完整流水线。避免旧方向路径再次变换输出。
- 工作区由捕获/设置窗口所有者分配和回收；分配失败、取消、HeapFree 失败和未知所有权要进入现有隔离/恢复流程。原始预览、源持有色表、worker 快照保持独立。
- 原 CImageEdits::Apply 的锐化预览分支（M1130.ds 10007720、case3）会按显示/原图高度条件调整参数，Palette8 例外。接 UI 前需要核对该分支和当前先编辑原图再 fit 的关系；不能只凭点运算的旧对照推断锐化预览等价。

下一阶段从 644 项索引建立新的 pipeline 基线和 before 副本；不要改 module-evidence-pins.json 或 indexed-evidence-pins.json 已覆盖的文件。当前 Core 仍拒绝非默认锐化，SOURCES 尚未把锐化接到绑定 DS，UI 也没有锐化控件。

Pi 后续采用逐命令 JSONL 和末尾完整汇总，避免对每个场景重写完整 JSON。当前索引版本 12 条命令用时 101.270 秒，O0/O2 各核对 12384 原始和 1686 索引带填充案例；x86/x64 数学 DLL 共 1648 次 ABI 调用通过。

整个驱动目标继续开放。非敏感扫描床测试页、Windows VM 强制停止的确认仍未收到；本轮没有打开 USB、访问文档、修改服务或操作 VM，不开展真实 START/采图。
