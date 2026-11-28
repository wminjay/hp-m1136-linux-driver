# 原生 Linux EWS：一次正常实机 GET

**当前 `nse_linux_run` 所有者及 HTTP/XML 核心已在 Pi/M1136 上完成一次真实正常查询。整个驱动仍未完成。** 本次为专用 ELF 探针直接链接当前 `status_ews.c`、`status_ews_linux.c`、`device_usb_linux.c` 源码；没有加载此前的共享库产物，也没有验证原厂用户库 ABI。

## 实际结果

- 当前源码在 Pi ARMv6/32 位以 GCC、`-Wall -Wextra -Werror -O2` 编译；31,508 字节 ELF 的 SHA256 为 `b4f25b27574158d373c4263d19d4e5f08b8544654dee754c5ae2b68e52a99c2f`。已收回原二进制，独立解析确认 ELF32/ARM，直接依赖仅 `libusb-1.0.so.0` 和 `libc.so.6`，具备 RELRO/NOW 及非可执行栈。没有链接 HP 软件核心。
- 默认启动仅输出计划；一次执行使用固定 `NSE_SERIAL`，bulk OUT 完整写入 **114 字节 GET**，一次 bulk IN 读取 **3,121 字节 HTTP 200**。这些数字不包含打开时的 USB 身份/描述符访问。
- 原生实现报告 `exchange_ok=1`、`close_result=0`、`dispose_result=0`、无保留设备对象；接口 release、close、libusb exit 均正常返回，原生子进程与 root 协调进程实际 wait 均为 0。
- 独立 Python HTTP 解块及 ElementTree 解析得到 **2,468 字节 XML**，按原命名空间/直接子节点路径取出的耗材序列号与原生结果一致。请求逐字节匹配原模板。完整回复与此前真实耗材 fixture 相同；回复未嵌入本探针，构建没有使用 fake USB 宏或 fixture 输入。

运行前通过现有封存源码检查 CUPS 活动作业列表和 AirSane 扫描状态，随后暂停四个固定单元、确认无 USB 持有者及相关监听连接。系统单元依赖使两条显式 stop 命令暂停了四个单元；完成后四条 start 命令恢复原四个 active 单元及原安装/触发配置。19 条 root 事件记录包括单次子进程启动、实际 wait、已知原生清理和恢复结果。

执行 SSH 全流程耗时约 50.24 秒，包含空闲检查和服务协调，**不是 USB 查询延迟测量**。构建、一次真实执行、只读取回产物是三个独立 SSH 操作；取回和本地核验没有再次查询设备。

## 证据位置

- `preparation/`：七项源码快照、编译/默认计划/ELF 检查命令、严格主机密钥 SSH 收据；本步骤不打开 USB。
- `execution/`：封存 root 程序、预期源/二进制摘要、一次真实操作的 SSH 收据。
- `artifacts/`：原生 stdout/stderr、root 事件、请求和完整 HTTP/XML 字节；摘要在 `artifact-pins.json`。
- `binary-evidence/`：实际运行的 ELF 及编译/导入/动态依赖检查输出；只读收集收据在 `collection/`。
- `independent-verification.json`：当前 `verify.py` 的核验结果。核验脚本只读取已有材料，不发 USB 请求。
- `final-check.json`、`current-source-pins.json`、`evidence-pins.json`：与 Windows 准备阶段共同核对的输入变化、当前源码和本阶段材料摘要；一致性核验通过不扩大实机验收范围。

## 验收边界

只关闭此源码路径的**一次正常固定 GET 与已知本地清理/服务恢复**子项。仍缺真实错误、断连、超时、取消 POST/物理作业关联、重复/闲置和争用验证；没有跨会话回复新鲜性的完整证明。此前共享库文件本身没有在本轮加载，原 DU_EWS 库 ABI、Windows 默认通道/内核联调、网络/SCSI 等仍开放。

本轮没有发送打印作业、扫描 START、取消或复位，没有采集图像。扫描玻璃台是否已有非敏感测试页仍待用户答复。Windows 安装恢复情况见[测试机记录](../windows-lab/REPORT.md)，完整范围仍按[验收矩阵](../../full-driver/REIMPLEMENTATION-MATRIX.md)执行。
