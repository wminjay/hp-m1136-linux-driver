# 独立 WIA 扫描器安装候选

该包将生产WIA2模块与扫描接口 `USB\VID_03F0&PID_042A&MI_02` 接线，含Windows 10 x86/x64 DLL和桌面INF。当前INF已通过一次原生WDK InfVerif `/h /v` 检查（含一条Events警告），尚未签名或通过Windows安装验收。完整TWAIN、打印、EWS和整包安装/卸载另有工作。

本项目使用独立CLSID `{E58A949C-F7CB-4450-8420-B3FBF851060A}`，保留标准IWiaMiniDrv/IStiUSD接口IID。INF与类工厂、ABI客户端共同使用此标识，不覆盖原厂COM类。安装到同一设备仍会改变该扫描接口当前绑定的驱动，需要备份和回滚验证。当前目标为Windows 10桌面驱动；该INF使用HKCR注册，不宣称Universal/DCH或Windows 11认证。

INF通过Windows自带`sti.inf`的USB安装/服务节接入`usbscan.sys`，不分发微软驱动文件、不加载新的内核驱动、不安装启动程序。原生WIA服务在本机架构的System32加载本机架构DLL。x64系统的32位客户端通过系统WIA代理访问服务，不向SysWOW64另注册32位WIA服务。INF不注册原厂UI扩展、图像滤镜或未实现的按键事件；使用系统默认WIA界面。固定平板属性为ADF=No、ScrollFeederOnly=No及七档75至1200dpi。

## 构建候选

先用`tools/build_wia_com_win32.py`分别构建两位数，再运行：

```sh
.venv/bin/python tools/package_wia_scanner.py --x86-build /absolute/x86-build --x64-build /absolute/x64-build --output /absolute/new-output
```

打包器需要`pefile`，核对当前源码、构建哈希、DLL架构/COM导出/类标识、INF节与硬件/文件接线。它不会运行PE、安装组件或生成签名。此项目特定检查不替代微软InfVerif。

2026-11-28在隔离WinPE x64 10.0.19041.1288中，使用微软WDK 10.0.26100.6584的x64 InfVerif实际解析当前INF，`/h /v`返回0、`INF is VALID`；工具显示使用10.0.26200规则。首次检查发现1258错误，现已把COM路径改为REG_EXPAND_SZ的`%%SystemRoot%%\System32\m1136_wia2_com_partial.dll`，避免把部署环境的DIRID路径提前固化到注册表。坏ClassGUID对照返回1627/1010，确认并非只运行了帮助页。

仍有2083警告：空`Scan.Events`节未使用。保留STI类安装器的Events声明且不注册未实现的事件；该警告的实际安装行为尚待完整Windows验证。`/info`解析出x86/amd64、最低OS 10.0和精确MI_02；其中Service为none，本次未验收sti.inf依赖解析或USBSCAN服务安装。结果依据界面观察转录，未取回虚拟机原始日志。详见[原生校验记录](../analysis/reimplementation/windows-infverif/REPORT.md)。

## 后续隔离 Windows 验收

以下安装步骤尚未运行。只在可恢复的专用测试系统中执行；先保存系统快照、当前设备实例/驱动oemNN.inf及完整SetupAPI日志，并用`pnputil /export-driver`导出具体旧驱动包到新目录。不得猜测oem编号或使用通配符删除驱动。

1. 对最终交付INF复核InfVerif及上述警告；对候选目录运行Inf2Cat生成目标系统目录，再用经授权的证书签名。记录WDK版本、完整命令、返回码和摘要。不要将未生成的CAT或未签名候选记为通过，也不关闭系统完整性检查。
2. 验证签名/目录后，通过PnP安装候选；保留分配给本包的确切oemNN.inf。确认只更新MI_02扫描接口，打印MI_00与EWS MI_01保持原绑定。
3. 核对原生注册表视图中的独立CLSID、USDClass、CreateFileName和真实设备路径。使用系统WIA客户端枚举、创建Flatbed项目并验证属性；再经确认非敏感测试原稿进行图像、取消/错误、重复作业测试。单纯DllGetClassObject成功不等于WIA服务集成成功。
4. 按记录的本包确切oemNN.inf执行卸载并恢复旧驱动；检查设备重新可用、原服务/驱动绑定恢复以及独立CLSID/文件的实际清理情况。目录与COM注册的清理由Windows实测确认，目前没有已验证的自动回滚承诺。

安装、真实WIA服务调用、原生COM/USB、签名及卸载/回滚均未验收。`DllRegisterServer`不是本包的注册方式；注册由INF完成，不应手工regsvr32后把它算作PnP安装成功。

安装接线依据[微软WIA INF文档](https://learn.microsoft.com/en-us/windows-hardware/drivers/image/inf-files-for-wia-devices)；架构来源路径依据[SourceDisksFiles文档](https://learn.microsoft.com/en-us/windows-hardware/drivers/install/inf-sourcedisksfiles-section)。设备MI_02标识同时与本地原INF及现有USB后端匹配。没有把原厂INF或商业DLL复制进候选包。
