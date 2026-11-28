# Gray8 亮度色表保真

2026-11-27（本地日期）。Native/FILE 的非反相灰度亮度已改为保留行索引、修改色表，并使用真实色表重采样。MEMORY 继续修改索引；现有反相灰度与其他像素类型保持各自处理分支。整个驱动仍未完成。

当前产物、源码及历史证据审计见 [本修订汇总](gray-checkpoint.json)与 [618 项输入摘要](gray-checkpoint-source-pins.json)。

旧路径把 Native/FILE 亮度写进行数据，再按线性灰度缩放，遗漏原 SDK 的色表及其重采样含义。当前 Native DIB 保留实际索引和色表，BMP24 按色表展开。修订也改变了 16 项已有高 DPI RGB 参考值：四个分辨率、Native/FILE 的正亮度及负对比度组合。其余黑白、RGB 和 MEMORY 参考值保留。

证据：

- [原版 SDK 调色板分支](original-gray-bitmap-results.json)：实际执行反相、强度 LUT 构造及调色板 remap，共 4,002 例，覆盖全部 2,001 级亮度和两种反相状态。每例 256 个索引保持不变，完整 256 项色表与查表参考一致。分配、palette get/put 和无状态回调为存储 fixture；不是整个 Apply 或 Windows 执行。
- [原版组件生成的传输参考](gray-reference-results.json)：72 组覆盖三传输、低/高 DPI、反相开关、六级亮度及现有方向/对比度。比较完整 Native DIB、BMP24、MEMORY 行和填充，共 177,136 字节，SHA-256 为 `e47a3349da5971fe5a7ca0942e6ca16fc9920b93b6ecc1b87c65c94391c8400b`。色表、重采样和方向来自原指令，DIB/BMP 包装沿用既有编码契约。
- [本地回归与四个 DS 构建](gray-host-20261128-010623-9800dc/result.json)：17 项测试方法通过，包括 1,244 个绑定场景的优化及 ASan/UBSan、72 组逐字节传输和既有记录、颜色、预览、设置、线程回归。x86/x64 交叉构建通过。
- [Pi 当前修订](gray-pi-20261128-010819-7c064a/result.json)：先将旧对象重新链接，与已归档 ELF 逐字节一致；按当前预处理依赖摘要重编译 2 个对象、复用 26 个对象。新 ELF 通过 72 组完整传输比对与 83 个灰度/其他控制场景，SSH wait0，stderr 为空，用时 122.777 秒。普通 uid1000、GCC12.2、ARMv6；目录 `/home/jamie/m1136-driver-builds/twain-gray-palette-20261128-010819-7c064a`。
- [当前双架构预览指令](color-PE-20261128-011953-798a6f/result.json)：针对本次新 DS 文件重新核对 17,568 次调用，旧/新预览向量、堆栈、非易失寄存器与完整宽度指针均通过；未作为 Windows 原生运行证明。

当前[源码候选包](delivery/m1136-twain-edit-order-source.zip)已通过[独立重建](source-rebuild-result.json)：165 项文件，85 项隔离测试方法通过，18 个 PE 与工作区产物逐字节一致。包大小 1,255,873 字节，SHA-256 为 `bef1fe0271ec7591c135ebed0a2073824a2d34ea60f1506109f6991c269fedf9`；不含原厂 DLL、驱动二进制、凭据或扫描文档。

当前更广的 Windows 回调核验、锐化/饱和度/缩放、完整原界面与多图、原生 Windows/实扫、SDK/WIA/内核、打印其余模式及安装卸载回滚仍开放。本轮未打开 USB、读取扫描文档、修改服务或操作 Windows VM。
