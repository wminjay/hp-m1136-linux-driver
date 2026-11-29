# Windows GDI 文件端口队列验收

基线为 `4123330`。新增脚本核对签名收据与 ISO 驱动清单，核对签名目录及八项驱动成员的 SHA-256。在隔离 Windows 来宾中，脚本用 PnPUtil 暂存候选，根据驱动存储的文件摘要确认实际发布的 INF，按驱动存储路径注册 Spooler 驱动。[驱动存储与 PnPUtil](https://learn.microsoft.com/windows-hardware/drivers/devtest/pnputil-command-syntax) [Spooler 驱动注册](https://learn.microsoft.com/powershell/module/printmanagement/add-printerdriver)

脚本建立仅有专用本地文件端口的队列，并调用相应架构的既有 GDI 客户端。它用实际 GDI 作业 ID 匹配 Spooler 最终状态。捕获与日志留在 `C:\M1136-GDI-Lab`。回滚先移除为验收创建的队列、端口和 Spooler 驱动，再按本轮实际分配的 INF 名称移除候选。保留 `collated.zjs` 和 `gdi.log`，可交给既有独立 JBIG 核验器确认页序和像素。本流程只使用文件端口。[GDI 探针和内容核验](../print-spooler-gdi/REPORT.md) [Spooler 作业查询](https://learn.microsoft.com/powershell/module/printmanagement/get-printjob)

Mac 上的 PowerShell 使用 Windows 命令替身，验证文本和数值状态的成功路径、作业失败与建队列部分成功后的回滚，以及 CAT 文件改变时的拒绝。打印 ISO 共 34 个文件，读回与输入逐字节一致。ISO SHA-256 为 `06f60ab5176741208ada16dfdcb057b57014034a50032fd4d6e60d908f527916`。[ISO](../../../toolchain/windows-driver-lab/gdi-queue-probe.e9vYzY/guest/m1136-print-signing.iso) [主机模型结果](../../../toolchain/windows-driver-lab/gdi-queue-probe.e9vYzY/host-tests.txt)

在隔离来宾用管理员 Windows PowerShell 运行 ISO 中的 `test_gdi_queue.ps1 -SignedDirectory C:\M1136-SignedPrint`，输入由同一介质的签名脚本生成。尚未在完整 Windows 来宾执行签名或队列验收，实际文件捕获、独立解码及回滚结果仍待验证。[签名入口](../print-signing/REPORT.md) [来宾状态](../windows-lab-external/REPORT.md)
