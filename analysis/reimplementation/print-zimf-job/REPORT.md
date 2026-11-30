# ZIMF 纯黑白位图转换为 PJL/ZJS

## 核对跨页 DEVMODE

基线为 `02758bb`。对既有原厂记录逐条解析后，10 份初始 DEVMODE 和 2 份写入流中的重置 DEVMODE 均对应正确的页尾设置，共 46 页。生产 IMF 路径现在校验并保存生效的 W DEVMODE，每页结束时核对页尾设置，再编码该页。显式传入页面参数的转换入口继续使用调用方设置。[原厂记录核对](../../../toolchain/windows-driver-lab/zimf-config.R2evDp/recorded-config.log) · [实现](../../../driver_reimplementation/native/print_zimf_job.c)

旧版接受损坏的起始设置和单独修改页尾介质的作业。修订后，损坏的起始或重置设置，以及页尾与当前设置冲突，均返回格式错误。流式处理器的介质冲突场景返回 Win32 错误 13，未打开输出端口。18 种纸型、11 种介质、600×400 dpi 覆盖、RET 与两种横向旋转仍通过 ZJS 字节对照。主机优化和 ASan/UBSan 通过，包括 21 处分配失败的回收检查。SDD 路线通过 624 项原几何对照。x86/x64 独立打印候选已重建并核对摘要，完整 Windows 队列和实体输出仍待验收。[旧版冲突复现](../../../toolchain/windows-driver-lab/zimf-config.R2evDp/before-media.log) · [主机优化结果](../../../toolchain/windows-driver-lab/zimf-config.R2evDp/optimized.log) · [ASan/UBSan](../../../toolchain/windows-driver-lab/zimf-config.R2evDp/sanitized.log) · [候选清单](../../../toolchain/windows-driver-lab/zimf-config.R2evDp/package/manifest.json)

Pi ARMv6 的优化构建也通过同一批作业与处理器回归，结果和主机一致。[Pi 验收](../../../toolchain/windows-driver-lab/zimf-config.R2evDp/pi.log)

## 核对 ZIMF 文档索引

基线为 `05b7dfe`。PJL/ZJS 转换现在核对文档索引的页数、各类记录的最后位置和每页的起止位置。索引缺少或重复必需字段、数组长度不对或位置与接收的记录不一致时，返回格式错误。内存与流式入口共用检查。流式打印处理器在打开输出端口前完成校验。[接收实现](../../../driver_reimplementation/native/print_zimf_job.c)

独立脚本从既有原厂文档夹具重新计算偏移。9 份有索引的文档覆盖 46 页，页数、16 项记录位置与每页起止均与原有索引相符。另一个零页夹具没有索引。[原厂索引对照](../../../toolchain/windows-driver-lab/zimf-index.mgLX8e/recorded-index.log)

旧版转换器接受篡改页数。修订后，7 个页数、记录位置、页边界、长度及重复标签反例都被拒绝，输出缓冲区保持原值。另一个流式反例由实际处理器代码读取，返回 Win32 错误 13，未打开或写入输出端口。主机优化和 ASan/UBSan 通过既有两页、跨页参数和三页逐份整理回归，SDD 回归通过 624 项几何对照。已重建 x86/x64 打印候选并核对包内摘要。完整 Windows 队列与实体输出仍待验收。[修订前失败](../../../toolchain/windows-driver-lab/zimf-index.mgLX8e/baseline.log) · [优化结果](../../../toolchain/windows-driver-lab/zimf-index.mgLX8e/optimized.log) · [ASan/UBSan](../../../toolchain/windows-driver-lab/zimf-index.mgLX8e/sanitized.log) · [候选清单](../../../toolchain/windows-driver-lab/zimf-index.mgLX8e/package/manifest.json)

Pi ARMv6 的 O0 和 O2 构建也通过同一批合成作业与处理器回归。[Pi 测试](../../../toolchain/windows-driver-lab/zimf-index.mgLX8e/pi-final.log)

## 初版转换器

基线提交为 `f7c14cc`。本阶段推进 P01 的 Windows 光栅输出路线。新增的 C 接口 `pz_build_job` 把独立 SD 文档序列化器产生的 ZIMF 作业转换为完整 PJL/ZJS。接收和压缩分别复用 `pz_write` 与 `pj_build_job`，整个转换可在没有 HP DLL 的环境中执行。

每页接收一幅覆盖页面的 BGR24 SRCCOPY 位图。黑白像素保留原极性，正负行距统一为自顶向下，输入行填充被跳过，输出每行补齐至 32 像素。纸张、纸盒、介质、分辨率、省墨、压缩模式、条带高度及作业份数由调用方提供，沿用现有 ZJS 数值语义。跨页 Reset 包与页尾、文档索引和结束标记按顺序处理，嵌入的 DEVMODE 与索引内容在此路径只作元数据。灰阶、彩色、非 SRCCOPY、源窗口或目标矩形不匹配均拒绝。页面数和位图总量受原生编码器限制，收到完整结束标记后才生成输出。失败时保持输出缓冲区，释放全部临时分配。

## 验证

- 以生产 `print_document.c` 生成两个合成页面和一个跨页 Reset。两页分别使用正负行距、不同宽度、不同每页参数和非零源行填充。首个 64 KiB 分块边界分别位于像素内部及源行填充内部。
- 对同一数学像素图独立构造打包位图，直接调用现有 `pj_build_job`。转换结果与直接作业的 2675 字节完全一致。检查 18 个分配位置逐项失败、10 项输入或输出拒绝，并核对临时内存和失败前的输出哨兵。
- 本机 O2、ASan/UBSan 运行通过。Pi ARMv6 ELF32 的 O0、O2 在普通用户临时目录验证同一合成用例。Windows x86/x64 均交叉链接为只导出 `pz_build_job` 的 DLL，两份 PE 导入表均为空。
- 既有 ZIMF 接收器复测通过 48 组分块、46 组标签、927 项拒绝和 20 项契约检查，其中生产文档接线覆盖 29 个合成页面。
- 既有原生编码器通过 362 项用例，公开 JBIG 参考完成 306 幅图像的编码及回读对照。Python 打印作业组使用该组指定的参考程序通过 25 项测试。

## 重建

从仓库根目录运行，选择新的临时目录保存二进制。

```sh
stage=$(mktemp -d /tmp/m1136-zimf-job.XXXXXX)
cc -std=c11 -Wall -Wextra -Werror -O2 -I driver_reimplementation/native \
  test_print_zimf_job.c driver_reimplementation/native/print_document.c \
  driver_reimplementation/native/print_zimf.c driver_reimplementation/native/print_job.c \
  driver_reimplementation/native/print_zimf_job.c -o "$stage/test"
"$stage/test"
```

Windows 核心可用 LLVM 以 `i686-pc-windows-msvc` 或 `x86_64-pc-windows-msvc` 为目标，使用 `-O2 -ffreestanding -fno-builtin -fno-stack-protector` 编译 `print_zimf.c`、`print_zimf_job.c`、`print_job.c`、`print_zimf_memory.c`。以 LLD 参数 `/nodefaultlib /dll /noentry /subsystem:windows,6.00 /export:pz_build_job` 按架构链接。

Windows 默认打印 DDI 仍通过原 GC 输出。后续需要从 Windows 打印设置获得适用的 ZJS 参数，覆盖原半色调及其他绘图记录，并通过完整 Windows spooler、安装回滚和物理纸面验收。本阶段是离线转换与合成作业验证。
