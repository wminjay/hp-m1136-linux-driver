# Windows M1136 独立打印安装候选

## 0.1.1.1 对应源码与隔离重建

源码 ZIP 收录 x86 和 x64 的打印设备、队列配置、RAW/IMF 处理器、语言监视器和状态程序的编译输入，以及 INF、SDD、构建脚本和 GPL 版本 2 全文。逐项核对 102 份源码和说明的摘要。从已解压的 ZIP 独立重新打包，两份归档逐字节一致，SHA-256 为 `8e81079eeb6672e65964c6d9856ff7d5efd5d02b5a10865956d15101c801d8db`。[重建说明](SOURCE.md) · [源码 ZIP](../../../toolchain/windows-driver-lab/print-corresponding-source.6wLPAq/m1136-print-0.1.1.1-source.zip)

从最终 ZIP 解压后在隔离目录用 Clang 20.1.2、LLD 23.1.6 和 pefile 2024.8.26 编译并组包。12 个驱动成员和清单均与 0.1.1.1 原候选逐字节相同。全部成员也与已测试签名包的文件及 WinVerifyTrust 验收清单一致。源码包未包含驱动二进制、微软 SDK、证书或原厂文件。Windows 运行和实体打印沿用各自的验收门槛。[重建回执](../../../toolchain/windows-driver-lab/print-corresponding-source.6wLPAq/verification.json) · [编译日志](../../../toolchain/windows-driver-lab/print-corresponding-source.6wLPAq/final-rebuild.log)

## 从实际队列查询打印处理器能力

基线为 `c87f0fe`。文件端口验收新增 `-RequireProcessorCaps`，用 `GetPrinterDataW` 从已核对的本地 IMF 队列读取 `PrintProcCaps_RAW` 和 `PrintProcCaps_IMF`。提交前和完成后分别核对短缓冲区返回的 36 字节需求，以及 16 和 36 字节的两版结构。回执保存返回字节。主机的 `--print-processor-caps` 要求两次观察均完整，且与同一回执中的签名处理器及队列绑定相符。验收脚本即使在查询失败时也会进入原有回滚流程。[来宾命令](../print-signing/WINDOWS-LAB.md) · [探针源码](../print-signing/PrintProcessorProbe.cs) · [Microsoft 能力查询契约](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/winsplp/nf-winsplp-getprintprocessorcapabilities)

本机通过 26 项相关 Python 回归和 16 项 PowerShell 队列模型。C# 的 P/Invoke 接到本机 Winspool 替身，通过一个成功和五个故障场景，并确认队列句柄关闭。模拟的六页打印证据仍通过像素核对，缺少完成后观察或份数字段错误的证据被拒绝。原版回执也通过默认模式。完整 Windows 上的实际队列调用仍待验收。[原生调用模型](../../../toolchain/windows-driver-lab/print-queue-caps.emlvoD/native-call-model.ps1) · [队列模型](../../../toolchain/windows-driver-lab/print-queue-caps.emlvoD/lifecycle/lifecycle-model.ps1) · [主机核验回执](../../../toolchain/windows-driver-lab/print-queue-caps.emlvoD/model-queue-caps.log)

0.1.1.1 的签名目录、证书和成员均沿用已完成的 WinPE 验收，并据原生回执生成队列脚本可读的签名清单。x86 和 x64 的 PowerShell 预检均通过。重建的签名及队列验收 ISO 读回 39 项，SHA-256 为 `97a4ec9877aa2c445906d902324209b2ffbc634747e60b79fad09a49508abdc0`。[签名回执](../../../toolchain/windows-driver-lab/print-queue-caps.emlvoD/signed/verified-catalog.json) · [新版验收介质](../../../toolchain/windows-driver-lab/print-queue-caps.emlvoD/signing-media/media-result.json)

## 0.1.1.1 测试签名与驱动存储回滚

基线为 `9ca1f51`。在两次独立启动的 x64 WinPE 19041 快照中生成并验证新版目录。原生 InfVerif 和 Inf2Cat 均退出 0，后者为 Windows 10 21H2 x86 和 x64 生成 5,852 字节目录，错误和警告均为零。使用独立的一次性代码签名证书签名，目录内成员表在签名前后逐字节一致。主机核对全部 12 项成员和候选清单。签名目录 SHA-256 为 `c1bde5bb949bd1d1d46a226db5bd7c417ade2e1236a5b8bdff063f7324efff16`。[原生目录回执](../../../toolchain/windows-driver-lab/print-caps-signing.2H4BmV/catalog-export/M1136Catalog/result.txt) · [Inf2Cat 日志](../../../toolchain/windows-driver-lab/print-caps-signing.2H4BmV/catalog-export/M1136Catalog/inf2cat.log) · [签名与成员摘要](../../../toolchain/windows-driver-lab/print-caps-signing.2H4BmV/catalog-verification.json)

Windows WinVerifyTrust 在证书临时受信任时接受双架构的 12 项目录成员。登记前和从两个存储移除后，原始处理器均返回 `0x800B0109`。修改了一个代码字节的 x64 处理器返回 `0x800B0100`。SetupAPI 暂存为 `oem0.inf`，读回并逐字节核对原生架构文件，然后撤销发布和存储副本。前后的 PnP 驱动清单逐字节一致。两次 WinPE 都通过关机命令结束，基础磁盘通过 QEMU 快照使用。[原生核验摘要](../../../toolchain/windows-driver-lab/print-caps-signing.2H4BmV/native-verification.json) · [驱动存储回执](../../../toolchain/windows-driver-lab/print-caps-signing.2H4BmV/native-export/M1136Verification/store.log) · [SetupAPI 日志](../../../toolchain/windows-driver-lab/print-caps-signing.2H4BmV/native-export/M1136Verification/setupapi.dev.log)

新版签名介质读回 39 个文件，验证介质读回 19 个文件。已签候选与公开证书留在本地。证书有效期 14 天，签名无时间戳，完整 Windows 的注册、队列能力查询和实体打印仍待验收。本轮用纸 0 张。[已签候选](../../../toolchain/windows-driver-lab/print-caps-signing.2H4BmV/signed/) · [签名介质清单](../../../toolchain/windows-driver-lab/print-caps-signing.2H4BmV/signing-media/media-result.json)

## 启用双向支持的文件端口验收

来宾脚本增加 `-EnableBidi`。启用模式要求签名包包含语言监视器，并用 Spooler 设置队列属性。在提交和完成时分别读取实际双向属性、驱动的监视器关联、发布 INF 与目录摘要。两个已安装文件和监视器注册均进入回滚核验。主机的 `--print-bidi` 要求同一次回执中的启用属性和完整 PJL 记录。[操作步骤](../print-signing/WINDOWS-LAB.md) · [来宾脚本](../print-signing/test_gdi_queue.ps1) · [主机核验](../../../tools/verify_windows_evidence.py)

生产 MONITOR2 在模拟 Spooler 的本地文件端口完成 OpenPortEx、StartDoc、WritePort、EndDoc 和 ClosePort。复刻监视器给 2,483 字节的 ZJS 加入 197 字节的 PJL 启动、EOJ 和同步记录。JBIG 参考解码器确认六页顺序为 1、2、3、1、2、3，三张逻辑页的 4800 × 6827 像素均匹配。导出模型拒绝缺少封装的作业、关闭双向支持的回读及将原始捕获申报为双向验收的情况。启用与关闭模式的队列模型各通过 13 个场景，证据回归通过 18 项。[监视器捕获核验](../../../toolchain/windows-driver-lab/print-bidi-capture.JFE2C9/verified-pixels.json) · [完整回执模型](../../../toolchain/windows-driver-lab/print-bidi-capture.JFE2C9/synthetic-bidi-receipt.json) · [双向队列模型](../../../toolchain/windows-driver-lab/print-bidi-capture.JFE2C9/bidi-queue-model.log)

Pi ARMv6 用当前源码完成同一模拟作业并通过像素核验。直接比较捕获时，两套 C 运行库产生了不同长度的 SYNCEND 随机令牌。按字段核对后，其余捕获字节以及内层 ZJS 完全一致。实体设备仍为上次故障时的 USB 地址，本轮未清除扫描占用或启动打印。[ARMv6 核验](../../../toolchain/windows-driver-lab/print-bidi-capture.JFE2C9/armv6-verified-pixels.json) · [Pi 状态](../../../toolchain/windows-driver-lab/print-bidi-capture.JFE2C9/pi-state.log)

重新构建了签名和全套验收 ISO，读回 39 和 85 个文件。现有 0.1.1.0 驱动文件继续使用相同的签名材料。完整 Windows 的实际 Spooler 作业、USB 双向状态和实体打印仍待验收。[验收 ISO 清单](../../../toolchain/windows-driver-lab/print-bidi-capture.JFE2C9/acceptance-final/media-result.json)

## 0.1.1.0 语言监视器与状态程序随包安装

打印 INF 用独立名称关联 `m1136_print_monitor.dll`，按 x86 或 amd64 将监视器与同目录启动的 `m1136-status.exe` 一并复制到打印目录 66002。打包器从对应生产源码构建并验证十个 PE，构建清单和签名脚本收录全部 12 个驱动文件。旧八成员清单仍通过签名流程模型。[INF](../../../driver_reimplementation/native/m1136print.inf) · [打包器](../../../tools/build_print_package_win32.py) · [打印目录 ID](https://learn.microsoft.com/en-us/windows-hardware/drivers/print/printer-dirids)

x64 WinPE 19041 上的原生 InfVerif 和 Inf2Cat 均退出 0，目录生成没有错误或警告。对目录进行测试签名后，Windows WinVerifyTrust 核对了全部 12 个成员。未信任证书和修改监视器 DLL 的对照均被拒绝。第一次签名的证书主体与来宾工具预设不同，随后使用符合预设的代码签名终端证书复测通过。驱动存储探针确认新包暂存、原生架构文件逐字节匹配和卸载回滚，前后驱动清单相同，证书已从来宾清除。[原生目录回执](../../../toolchain/windows-driver-lab/print-monitor-package.oIjB17/catalog-export/result.txt) · [签名验证](../../../toolchain/windows-driver-lab/print-monitor-package.oIjB17/verification/result.txt) · [驱动存储回执](../../../toolchain/windows-driver-lab/print-monitor-package.oIjB17/verification/store.log)

文件端口验收已增加 Spooler 关联、两份安装文件的摘要与回滚检查。该测试队列关闭双向支持，以保留可独立解码的 ZJS 捕获。旧包队列模型通过 16 个场景，新包通过 13 个场景，证据核验通过 17 项。新版签名 ISO 与全套验收 ISO 分别读回 39 和 85 个文件。完整 Windows 的注册、实际队列、监视器作业回调和实体打印仍待验收。[来宾验收步骤](../print-signing/WINDOWS-LAB.md) · [新包队列模型](../../../toolchain/windows-driver-lab/print-monitor-package.oIjB17/queue-monitor-model.log) · [签名 ISO 清单](../../../toolchain/windows-driver-lab/print-monitor-package.oIjB17/signing-final/media-result.json) · [验收 ISO 清单](../../../toolchain/windows-driver-lab/print-monitor-package.oIjB17/acceptance-final/media-result.json)

基线提交 `598455c`。新增 v3 Printer INF 以及独立 SDD 数据文件。INF 在 x86 与 amd64 上选择各自的打印 DDI、配置 DLL 和处理器 DLL。DDI 使用独立 Winspool 路径，处理器名为 `M1136Imf`。打印驱动和数据文件映射到目录 66000，打印处理器映射到目录 66001。候选使用独立的驱动名和手动选择标识，适合在隔离来宾建立测试队列。[打印 INF 文件条目](https://learn.microsoft.com/en-us/windows-hardware/drivers/print/printer-inf-file-entries) [打印目录 ID](https://learn.microsoft.com/en-us/windows-hardware/drivers/print/printer-dirids) [按架构选择介质目录](https://learn.microsoft.com/en-us/windows-hardware/drivers/install/inf-sourcedisksnames-section)

候选数据文件包含 M1136 的 18 个纸型、普通纸、自动和手动进纸、600 dpi 及实际可打印区域参数。配置 DLL 导出 `DrvPrinterEvent`，接受队列初始化。默认模式随队列的 DataFile 解析，不需要初始化私有注册表项。现有 `DrvDocumentProperties` 和 `DrvDocumentEvent` 继续提供程序调用路径。设备能力、交互属性页和完整配置界面仍待实现与验收。[DrvPrinterEvent 契约](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/winddiui/nf-winddiui-drvprinterevent)

## 已验证

- 打包器调用三个生产构建入口，核对六个 PE 的架构、完整导出集合与 Windows 系统导入。交付内容为两个架构各三个 DLL、一份 INF 和一份 SDD。目录不包含原厂二进制或原厂 SDD 文件。
- 两次独立构建的候选文件和哈希清单逐字节相同。本地核对 INF 的两条架构源路径、复制目录和八个文件的 SHA-256。
- 生产解析器读取独立 SDD，通过 624 项原有纸张几何对照。两条 W 模式入口经 SU、PDEV 和序列化器生成预期的合成 A4 ZJS 作业。原 SDD 的六个列表、三份默认值及几何对照也通过。优化及 ASan/UBSan 均完成。
- 本机合成 Win32 服务用独立与原 SDD 分别验证队列默认值、事件包装、公开模式合并、坏文件和释放路径。另核对 `DrvPrinterEvent` 的有效队列和空输入。

## 重建和安装验收

从根目录以本地 `.venv/bin/python` 调用 `tools/build_print_package_win32.py`，参数与现有 Windows 构建器相同。传入新输出目录，保留工具入口名 `llvm-dlltool` 和 `lld-link`。候选位于 `driver/`，`manifest.json` 记录每件文件大小、摘要及 PE 契约，`build/` 保存架构构建材料。重跑现有 SDD 对照时，以候选数据文件替代第一个参数，第三个参数指定 `--package`。如需检查转换，按已有命令定义 `TEST_ZIMF_JOB` 并链接 `print_job.c`、`print_zimf.c` 和 `print_zimf_job.c`。[SDD 对照和构建](../print-sdd/PROFILE.md) [已验证的模式到 ZJS 路径](../print-zimf-job/MODE.md)

候选仍需原生 WDK InfVerif、生成 CAT 和签名。完整 Windows 验收应在已安装驱动后选定来宾的测试端口，并用 `Add-Printer` 显式设置 `-PrintProcessor M1136Imf -Datatype IMF`，因为 NT 的打印 INF 不使用 `DefaultDataType`。完整 Windows 队列创建、卸载回滚、打印应用和设备出纸均尚待实测。[Windows 打印 INF 的队列数据类型说明](https://learn.microsoft.com/en-us/windows-hardware/drivers/print/printer-inf-file-entries) [Add-Printer 队列参数](https://learn.microsoft.com/en-us/powershell/module/printmanagement/add-printer)
