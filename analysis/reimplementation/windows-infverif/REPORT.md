# 原生 WDK InfVerif 检查与 WIA 注册路径修复

2026-11-28，当前 WIA INF 和五个 EWS 目标 INF 在隔离 WinPE x64 中通过微软 InfVerif `/h /v` 检查；WIA 保留一条空 Events 节警告。首次检查实际发现并修复 WIA COM 注册路径的错误1258。完整驱动目标继续开放。

## 环境和输入

- 基线提交：`79caf75f90cc7ccab1ce2b963c12e053ddfe16a8`，接续 [WinPE TWAIN 实测](../windows-lab-fresh/REPORT.md)。
- 测试机：`M1136 Driver Lab Fresh x64`，WinPE x64 `10.0.19041.1288`，网络、共享目录和真实USB传递保持关闭。
- 微软官方 NuGet `Microsoft.Windows.WDK.x64/10.0.26100.6584`，包 SHA-256 `c393d03dfb640b5c92f546b32f6770ef68cd3aaf691956e7d66d8e2c28a1b55e`。
- 实际 x64 `infverif.exe`：637296字节，SHA-256 `859e311fc5fcdbc041750e50f3673258cbf90f46dbb170c27d7f9fc4f2afdf3a`，成员路径 `c/tools//10.0.26100.0/x64/infverif.exe`。
- 工具 `/h /v` 显示使用 OS build `10.0.26200` 规则。没有用旧规则覆盖或屏蔽错误。
- WIA 输入来自当前源 INF 及既有双架构 WIA DLL；五个 EWS 输入来自 `ews-kernel-legacy/builds-final` 的收据固定包。仅检查 INF；这些 DLL/SYS 没有在本轮加载。

工具与ISO留在本地忽略的 `toolchain`，不进入Git或源码交付。`media-r1.json`、`media-r2.json`保存输入与ISO摘要；`payload-r1`、`payload-r2`保存项目自有INF，`go-r1.cmd`、`go-r2.cmd`保存确切命令。每轮从D盘只读介质复制项目输入到新的X盘RAM目录，并逐条保存实际 `%errorlevel%`。

## 原生结果

证据来自本次 CUA 截图中的控制台内容和逐项人工转录。`native-r1-observation.json`、`native-r2-observation.json`不是取回的原始guest日志；原始输出仍在运行中WinPE的 `X:\m1136-inf-r1` 和 `X:\m1136-inf-r2`。没有把宿主机静态检查或未运行的命令计为原生通过。

| 输入 | r1 返回码 | r2 返回码 | r2 解析结果 |
|---|---:|---:|---|
| WIA `/info` | 0 | 0 | r1明确解析出x86/amd64、最低OS10.0、MI_02 |
| WIA `/h /v` | 1627 | 0 | VALID，2083警告：空Scan.Events节 |
| 坏ClassGUID对照 `/h /v` | 1627 | 1627 | NOT VALID，1010错误 |
| EWS win7-x86-19041 | 0 | 0 | VALID，无错误/警告 |
| EWS win7-x64-19041 | 0 | 0 | VALID，无错误/警告 |
| EWS win10-x86-19041 | 0 | 0 | VALID，无错误/警告 |
| EWS win10-x64-19041 | 0 | 0 | VALID，无错误/警告 |
| EWS win10-x64-26100 | 0 | 0 | VALID，无错误/警告 |

r2逐项显示每个有效输入检查1个INF；五个EWS分别用时32/30/28/27/21ms，WIA31ms，坏样本36ms。它们都是在同一WinPE中解析不同目标包，不能算作在五个完整操作系统中安装或运行驱动。

r1有效WIA只有一条Events警告；先前进度消息提及的第二处DeviceData警告属于坏ClassGUID对照。坏对照中架构识别失败且DeviceData/Events被报未使用，不作为有效INF的诊断。

## 实际修复

原WIA INF用 `%11%\m1136_wia2_com_partial.dll` 的REG_SZ注册InProcServer32。InfVerif报1258，指出离线部署或系统更新时提前展开的目录可能不正确。现在改用 `0x00020000`（REG_EXPAND_SZ）与 `%%SystemRoot%%\System32\m1136_wia2_com_partial.dll`；CopyFiles仍指向本机架构的System32。项目打包器和拒绝测试同步要求正确路径及类型，旧DIRID路径或REG_SZ均拒绝。

这是安装元数据修复，生产C源码、DLL/SYS字节未变。重用并核对既有构建收据；本轮不重复编译或声称新增ARM/Windows模块执行。源码交付和候选包的一致性检查见 [BUILD.md](BUILD.md)。

## 保留的限制

STI文档规定Events扩展声明；当前没有实现按键事件，因此保留空节，不添加虚构事件或启动程序。InfVerif仍报2083，这一节的实际安装行为须在完整Windows验证。该保留理由是基于文档的实现判断，不是警告已被Windows安装测试排除。

r1 `/info` 的Service显示none。本轮没有验收sti.inf依赖解析、USBSCAN服务安装、WIA服务激活或COM环境变量展开。`/h`是签名要求规则检查，不代表已经生成CAT、通过签名、WHQL或安装验收。Windows 7目标仅指既有INF的目标装饰，也不代表新版WDK仍提供Windows 7认证。

未安装/卸载驱动，未生成目录、签名或加载内核，未实扫，未操作原暂停VM。检查后恢复官方系统ISO并关闭自己的命令提示符；新机仍停在未勾选的Windows许可页，Next禁用。原VM仍paused。接受EULA的确认尚未收到，完整Windows尚未安装。

## 一手依据

- [微软InfVerif命令行](https://learn.microsoft.com/en-us/windows-hardware/drivers/devtest/running-infverif-from-the-command-line)与[/h模式](https://learn.microsoft.com/en-us/windows-hardware/drivers/devtest/infverif_h)：模式和规则范围。
- [INF验证错误与警告](https://learn.microsoft.com/en-us/windows-hardware/drivers/devtest/inf-validation-errors-and-warnings)：1258路径在运行时解析、2083未使用节。
- [WIA设备INF](https://learn.microsoft.com/en-us/windows-hardware/drivers/image/inf-files-for-wia-devices)：STI扩展、Events与USB Include/Needs。
- [通过NuGet安装WDK](https://learn.microsoft.com/en-us/windows-hardware/drivers/install-the-wdk-using-nuget)：官方工具来源。
