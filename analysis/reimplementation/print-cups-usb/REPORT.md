# Pi 上 CUPS 作业交接独立 USB 的实机验收

基线为 `6b5c76b`。本次测试输入为三页合成 PDF，每页分别带一、二、三个黑色标记。隔离 CUPS 调度器的 `M1136Lab-1` 使用 `pdftopdf`、`gstoraster` 和独立 `rastertom1136` 生成文件端口输出 `capture.zjs`。这个捕获与 Pi `cupsfilter` 输出逐字节一致，复制为 [固定测试作业](job.bin)。作业为 2483 字节，SHA-256 为 `46b0d2a380fbcdbf350da34a1bb5109d2e401884506d3b5fd3e6f88c69677818`。独立 JBIG 解码核对画布 4800×6827、设备份数 1，标记顺序为 1、2、3、1、2、3。[CUPS 文件端口验收](../print-cups-filter/REPORT.md)

在现有一次性打印维护流程中增加显式的 `--cups-collated` 夹具选择。准备器和独立 USB 发送进程核对此作业的摘要，父进程对实际返回的作业及 USB 计数独立复核。原有直接编码夹具仍有独立摘要。本机相关 20 项测试和 Pi 准备包的 9 项测试通过，包含两个来源之间的回执替换拒绝。[Pi 准备记录](../print-copies/preparation/20261129-070451-5b2047/ssh-result.json)

## 实机结果

- 独立 libusb 后端只发出一次作业，原生返回 0，确认全部 2483 字节。已从 Pi 取回实际发送的作业文件，与隔离 CUPS 文件端口原捕获逐字节比对。随后直接解析 29 轮设备原始回复，页数从 5773 逐次增至 5779，最终恢复到设备状态 `10407`。[主机复核](../print-copies/execution/20261129-070543-cb3291/host-verification-collated.json)
- USB 接口正常释放、关闭。子进程、根控制器和 SSH 均返回 0，190 项私有证据完成核验。四项服务恢复 active，另一次查询确认生产 CUPS 队列空闲。[执行记录](../print-copies/execution/20261129-070543-cb3291/ssh-result.json)
- 已验证的是 CUPS 文件端口采集后经维护流程交接的固定作业。常规队列直接调用独立 USB 后端、纸面顺序、Windows 原生安装和独立图像扫描仍待验收。
