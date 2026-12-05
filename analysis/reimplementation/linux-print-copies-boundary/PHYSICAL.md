# A4 份数和页序纸面验收

单页 A4 已有纪实出纸；[现有标尺样张](../print-cups-single-sheet/GEOMETRY.md)可以直接量，不必为了这项重新打印。本页只补两页文档、两份输出及整理顺序的纸面验收。不把软件输出或打印机计数当作纸面证据。

## 生成同一份样张

从仓库根目录执行，不会访问 CUPS 或 USB：

```sh
PYTHONPATH=. python3 -B analysis/reimplementation/linux-print-layout/verify_copy_witness.py \
  --generate ./m1136-a4-copy-witness.pdf
```

PDF SHA-256：`d23e8431bd7b114ffbd0309b83390c0dd8ee6bc16f24fceac1bdb80ec87e612d`。它含两张纵向 A4，中心分别为大写 **A、B**，左上有短横线、右下有竖线，无字体或外部原稿依赖。隔离回放的每页黑像素占比低于 1.5%。方向标记用于检查倒置；它们不替代已有的毫米标尺验收。

## 恢复后的纸面步骤

1. 按[恢复步骤](../linux-deb/PHYSICAL.md#使用候选恢复程序不安装候选包)确认同机新连接、一次 GET6 及正常关闭，按照[操作指南](../linux-deb/OPERATOR.md)为候选开独立维护窗口。记录实际包版本、候选包摘要、USB 连接和原有服务状态。确认无未完成作业、无其他客户端提交，预置 A4 普通纸；不在设备仍保留 `scan` 租约时提交作业。
2. 复核 PDF 摘要。作业走独立 `M1136Independent`，一次只提交一个普通 PDF，不在客户端预先扩份。先做两份逐份整理：`copies=2`、`multiple-document-handling=separate-documents-collated-copies`（预期 **A B A B**）。确认作业完整结束且原 USB 持有已释放后，再单独做两份非逐份整理：`copies=2`、`multiple-document-handling=separate-documents-uncollated-copies`（预期 **A A B B**）。两次共八张，若首轮结果不确定就停止，不重发。如果只需要验证某一种整理模式，一轮四张就足够；另一模式继续标为未验证。
3. **按出纸时间**记录每张，不用成摞后的从上到下顺序。逐张检查正面 A/B、左上短横、右下竖线，背面为空，无遮盖或额外空白页。保留 CUPS 作业 ID、实际参数、驱动发送与结算回执、观察者的纸面记录。若采集页计数，只用独立只读查询，在已知作业全部结算后进行；页计数只作旁证。记录拒绝、缺页、卡纸及异常结算，不重放不确定的 USB 写入。
4. 停止提交，核对两类作业均已结算后再按维护窗口流程回退，保留原快照和回执。等候前后 `scan` 等占用标记变化时不要手动清空。

示例为 Pi 私有套接字上的两份逐份整理；其他客户端需分别留存实际 IPP 参数。后台接受任务不等于完成，不能直接接着提交第二轮。

```sh
CUPS_SERVER=/run/m1136-independent-cups/cups.sock \
  lp -d M1136Independent -n 2 -o media=iso_a4_210x297mm \
     -o sides=one-sided -o number-up=1 \
     -o multiple-document-handling=separate-documents-collated-copies \
     -- ./m1136-a4-copy-witness.pdf
```

| 作业 ID | 预期顺序 | 实际出纸时间顺序 | 单面及方向 | 驱动完成／USB 释放 | 证据路径 |
| --- | --- | --- | --- | --- | --- |
| `M1136Independent-7` | ABAB | ABAB（用户实机确认） | 单面、左上短横/右下竖线正常（用户实机确认） | 已结算，租约归零，设备印次 +4 | `toolchain/windows-driver-lab/local-lab81-release/pi-lab81-print-witness-and-scan.log` |
| `M1136Independent-8` | AABB | AABB（用户实机确认） | 单面、左上短横/右下竖线正常（用户实机确认） | 已结算，租约归零，设备印次 +4（5790→5798） | `toolchain/windows-driver-lab/local-lab81-release/pi-lab81-print-witness-and-scan.log` |
