# Windows 打印 INF 原生验证

基线 `ef7ad58`。在外置隔离测试机的 WinPE x64 10.0.19041.1288 中，实际运行微软 WDK InfVerif 10.0.26100.6584。签名要求检查显示使用 OS build 10.0.26200 的规则。读取的是只读 ISO 上与当前打印候选一致的 INF，输出和退出码为控制台观察。第二、三轮诊断同时保存在 WinPE 的 `X:\m1136-*.txt` RAM 盘文件中。[测试机](../windows-lab-external/REPORT.md) [微软验证工具](https://learn.microsoft.com/en-us/windows-hardware/drivers/devtest/running-infverif-from-the-command-line)

| 候选 | 常规 `/v` | 签名要求 `/h /v` |
| --- | --- | --- |
| 初始 | 返回 0，警告 1324、1296、2083 | 返回 1627，错误 1324、1296，警告 2083 |
| 文件锁定与段落调整后 | 返回 0，警告 1296 | 返回 1627，错误 1296 |
| 当前 | 返回 0，VALID，零诊断 | 返回 0，VALID，零诊断 |

- 1324 指出缺少 `PnpLockdown=1`。现已设置，避免由外部应用直接修改安装的驱动文件。[INF Version 节](https://learn.microsoft.com/en-us/windows-hardware/drivers/install/inf-version-section)
- 2083 将打印机数据段报为未使用。两个架构共享同一安装段，现将四个打印字段直接放入该段并保持原值。[打印 INF 安装节](https://learn.microsoft.com/en-us/windows-hardware/drivers/print/printer-inf-file-install-sections) [打印字段契约](https://learn.microsoft.com/en-us/windows-hardware/drivers/print/printer-inf-file-entries)
- 1296 指出手动型号没有声明关联设备服务。现为该用户态打印包声明 `AddService=,2`，表示没有 PnP 功能驱动。图形、配置和打印处理器仍由系统打印组件加载。[微软空服务声明](https://learn.microsoft.com/en-us/windows-hardware/drivers/install/inf-addservice-directive) [打印处理器安装](https://learn.microsoft.com/en-us/windows-hardware/drivers/print/installing-a-print-processor)

当前本地候选位于 `toolchain/windows-driver-lab/print-infverif-final.nq0AuX/candidate/driver`。两次 x86/x64 打包的文件和清单逐字节一致。与上一候选比较，仅 INF 变化。验证介质 `print-inf-r3.iso` 已读回并与源目录逐文件比较。其 SHA-256 为 `0a24510a7fb97fdcdf4750b0f0b90df53cdb184e14b61fd75ef00f4a3ef703cf`，当前 INF 为 `e64aa590255381c03c8a3b8058e025e6758e16227333ccd6d6461876e7fa5bce`，微软工具为 `859e311fc5fcdbc041750e50f3673258cbf90f46dbb170c27d7f9fc4f2afdf3a`。

本轮结束时已重新挂载官方安装镜像，外置副本停在未勾选的许可页。WinPE 缺少 `sc.exe`，完整系统的 Spooler 和扫描服务仍待核验。目录生成、签名、队列安装和卸载回滚也仍待验收。
