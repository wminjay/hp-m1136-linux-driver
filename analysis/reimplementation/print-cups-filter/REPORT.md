# CUPS Raster 到独立 PJL/ZJS 的筛选器

基线为 `6205721`。新增 `rastertom1136` CUPS 筛选器和独立 PPD。CUPS 提供 PDF 到光栅的转换，自有 C 核心负责 JBIG、PJL 和 ZJS。PPD 提供 A4、600 dpi、单面普通纸和单色输出。筛选器读取 CUPS Raster v3 的 1 位 K 或 8 位灰度，使用 4800×6827 的可打印画布。页头的份数用于逐页设备复制或整套整理，上游已经展开的份数按页头的单份处理。[CUPS Raster API](https://openprinting.github.io/cups/doc/api-raster.html) [筛选器接口](https://www.cups.org/doc/api-filter.html)

每次只保留一页二值光栅，压缩后保留在有界的作业缓冲区。收到完整末页和 EOF 后，才将完整作业写到标准输出。错误输入不会发布部分作业。此筛选器可接本地文件、标准输入或 CUPS 作业管道。

## 验证

- macOS 上用私有 CUPS 筛选器目录实际运行 `cupsfilter`。链路由 `cgpdftoraster` 与 `rastertom1136` 组成。三页 PDF 请求两份逐份整理，输出 2483 字节，SHA-256 为 `d088345c1c266a91582a8bed66e6be963982c09c8234c5e4703c3b00e0876608`。[cupsfilter](https://openprinting.github.io/cups/doc/man-cupsfilter.html)
- 主机优化和 ASan/UBSan 都通过三页两套、设备逐页复制及灰度输入测试。独立 JBIG 解码后与对应 CUPS 光栅逐像素一致。八个反例检查空作业、不支持的压缩、截断页、残留字节、不支持的模式、错误行宽、介质字段及混合份数。所有反例均失败且标准输出为空。
- Pi 上在 ARMv6/32 位使用发行版 libcups 2.4.2 构建同一筛选器。实际 `cupsfilter` 自动选择 `pdftopdf`、`gstoraster` 和 `rastertom1136`，三进程均成功退出。独立解码确认 4800×6827 画布、每页设备一份和标记顺序 1、2、3、1、2、3。Pi 的 PDF 光栅与 macOS 有像素差异，两份记录在各自作业内一致。Pi 作业为 2483 字节，SHA-256 为 `46b0d2a380fbcdbf350da34a1bb5109d2e401884506d3b5fd3e6f88c69677818`。
- Pi 的隔离 CUPS 调度器仅监听私有 Unix socket。`lpadmin` 注册测试 PPD 和文件端口，`lp` 提交 PDF 作业 `M1136Lab-1`，`lpstat` 和服务日志均确认完成。文件端口捕获与 Pi `cupsfilter` 输出逐字节一致。隔离调度器正常停止，生产 CUPS 服务的调用 ID 前后相同。[CUPS 调度器](https://openprinting.github.io/cups/doc/man-cupsd.html)

隔离队列的第一轮因测试临时目录对 `lp` 不可写而失败，第二轮在核对路径时遇到 `lpstat` 将文件 URI 显示为去掉方案名的路径。修正测试目录权限和路径判定后，第三轮走完提交、筛选、文件端口及正常关停。各次队列独立，测试作业只使用文件端口。

## 重建与使用

需要 libcups 的开发头文件和库。在 Linux 上，光栅头文件可能由 `libcupsimage2-dev` 提供。以下命令在项目根目录构建筛选器。

```sh
cc -std=c11 -O2 -Wall -Wextra -Werror \
  driver_reimplementation/native/print_cups_filter.c \
  driver_reimplementation/native/print_job.c -lcups -o rastertom1136
```

将编译好的可执行文件放进 CUPS 2.x 测试环境 `ServerBin` 下的 `filter` 目录，并用 `m1136-cups.ppd` 配置测试打印机或执行 `cupsfilter -e -p m1136-cups.ppd -m printer/m1136`。CUPS 与独立 USB 后端的连接、物理出纸和更多纸型、介质、分辨率仍待验证。
