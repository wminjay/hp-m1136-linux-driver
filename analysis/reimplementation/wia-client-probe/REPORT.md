# Windows WIA 平板枚举验收

外置来宾介质新增 `test_wia_binding.ps1`。脚本核对签名收据和三个驱动成员，要求选择唯一连接的 M1136 扫描接口，记录现有扫描及同设备其他接口的绑定，并导出原 OEM 扫描驱动。它使用 PnPUtil 暂存和安装签名候选，再从驱动存储核对实际发布的 INF 及目录摘要。实际绑定匹配后，脚本检查原生 WIA 客户端和 x64 系统上的 32 位客户端。[Microsoft PnPUtil 说明](https://learn.microsoft.com/windows-hardware/drivers/devtest/pnputil-command-syntax) · [来宾操作说明](../print-signing/WINDOWS-LAB.md)

清理前会再次核对相关接口。脚本只卸载本次确认的候选，保留 PnP 日志和结果，并核对原驱动绑定、其他接口、候选文件和 COM 注册。假如 Windows 选择其他排名更高的包，脚本记录该结果并清理暂存的候选。主机的九个模型覆盖成功、探针失败、排名未选中、部分暂存、卸载失败、其他接口发生变化、备份失败、候选已存在和签名目录被篡改。来宾原生 PnP 执行、原绑定实际恢复和图像传输仍待验收。[模型结果](../../../toolchain/windows-driver-lab/wia-binding-model.HbzNfu/test.txt)

基线为 `2524b7a`。面向隔离的 Windows 10 验收机，新增应用端 WIA 探针。它要求当前扫描接口 MI_02 的完整实例 ID 及安装时分配的 `oemNN.inf`。探针读取 PnP 绑定和设备软件键，核对独立类标识、原生 COM 注册路径、线程模型和已安装 DLL 的候选摘要。64 位系统的 32 位客户端校验原生 DLL 时通过 Sysnative 访问系统目录。[驱动软件键](https://learn.microsoft.com/en-us/windows-hardware/drivers/install/devpkey-device-driver)

应用端通过 WIA Automation 按 PnP ID 精确连接这个设备，要求其返回唯一的平板采集项，并报告当前 DPI、宽高、数据类型和位深。探针不采集图像。属性编号与本地微软 SDK 10.0.26100 的 `WiaDef.h` 核对。[WIA 连接对象](https://learn.microsoft.com/en-us/previous-versions/windows/desktop/wiaaut/-wiaaut-deviceinfo) [平板项类别](https://learn.microsoft.com/en-us/windows-hardware/drivers/image/wia-ipa-item-category)

Mac 上的 PowerShell 通过七个模型用例，覆盖成功属性读取、目标缺失和重复、平板项缺失和重复、必需属性缺失，以及 PnP 发布 INF 不匹配。含探针的 WIA 签名 ISO 有 28 个文件，经 ISO 读回与输入内容一致。ISO SHA-256 为 `064bd6604219c016a1cfe9ffdf66822868ef6c27a406147e8ebe67bdc8f31302`。[验收介质](../../../toolchain/windows-driver-lab/wia-client-probe.5SZLlk/guest/m1136-wia-signing.iso)

在验收来宾安装实际候选后，从 ISO 运行 `probe_wia.ps1 -InstanceId <MI_02完整实例ID> -PublishedInf <实际oemNN.inf>`。保留原生及 32 位 Windows PowerShell 的结果以验证同一个设备实例。当前尚未执行 Windows 探针、PnP 安装、图像传输或回滚。[Windows 扫描候选安装流程](../../../driver_reimplementation/WINDOWS-SCANNER.md)

## 单页 BMP 采集验收

完整 Windows 介质的绑定脚本新增 `-CaptureTestPage`。显式启用后，原生 WIA 客户端以候选默认的 75 dpi 彩色设置请求一次 BMP，维持同一次驱动安装和回滚。查看平板属性的默认调用不采集图像，x64 系统的 32 位联检也仅查询属性。主机验收器将 `wia-scan.bmp` 与签名绑定的原生客户端回执关联，独立核对摘要、尺寸、24 位像素、逐行完整性和像素变化。[验收步骤](../print-signing/WINDOWS-LAB.md) · [Microsoft WIA Transfer](https://learn.microsoft.com/en-us/previous-versions/windows/desktop/wiaaut/-wiaaut-iitem-transfer)

Mac 上使用 ISO 读回的脚本和模拟 WIA 对象完成一次 BMP 取图及证据导出。已有输出路径被拒绝，默认枚举没有触发取图。主机验收器核对 2×2 合成图像，同时验证打印样本和 WIA 回滚。11 项绑定与回滚模型通过，包括缺少采集回执时仍回滚。6 项主机回归通过。新版 ISO 为 16691200 字节，79 个文件通过读回核对，SHA-256 为 `a4188239104ff044225701038e5a6f880459dfe938bf505c4e3a281f225b2428`。实际 Windows 来宾、WIA 传输和实体纸面仍待验证。[模拟取图与导出](../../../toolchain/windows-driver-lab/windows-wia-image.L0xCcg/port-model.txt) · [绑定模型](../../../toolchain/windows-driver-lab/windows-wia-image.L0xCcg/binding-model.txt) · [新版 ISO](../../../toolchain/windows-driver-lab/windows-wia-image.L0xCcg/guest/m1136-windows-acceptance.iso)

## 全新 Windows 上的首次绑定与清理

基线为 `0160528`。验收脚本支持扫描接口尚未绑定驱动的全新 Windows 安装。无 INF 时要求 PnP 明确报告问题代码 28。原有正常驱动的路径继续备份 OEM 驱动并验证恢复。记录扫描接口及同设备其他接口的 INF、状态和问题代码，等待扫描接口重新枚举，并核对原状态、候选包及残留文件。主机验收器同时验证新增字段，并继续读取此前正常绑定的回执。[微软设备管理器代码 28](https://learn.microsoft.com/windows-hardware/drivers/install/cm-prob-failed-install) · [PnP 设备属性](https://learn.microsoft.com/en-us/powershell/module/pnpdevice/get-pnpdeviceproperty)

使用新版 ISO 读回的脚本在 Mac PowerShell 运行 16 项模型，覆盖未绑定时成功、延迟恢复、错误恢复、代码缺失、禁用及此前已绑定的路径。主机 CLI 接受完整模拟导出，拒绝重新生成摘要后仍与原状态不符的回执。9 项 Python 回归通过。通用 ISO 的 79 个文件读回一致，SHA-256 为 `0ed91ebf4a66ac4c3bf7e559281d0c4631973b0982bdbcf4babcacfe5150d10a`。完整 Windows 的 PnP 执行和实体 WIA 采集仍待验收。[绑定模型](../../../toolchain/windows-driver-lab/windows-wia-clean-binding.lumi7I/binding-model.txt) · [主机核验](../../../toolchain/windows-driver-lab/windows-wia-clean-binding.lumi7I/export-model.txt) · [介质清单](../../../toolchain/windows-driver-lab/windows-wia-clean-binding.lumi7I/guest/media-result.json)
