# WIA 采集参数与图像处理层的兼容修正

已修正 WIA 采集入口对非零亮度、对比度返回 E_NOTIMPL 的差异。现在与原包采集层一致：读取这些属性，但不据此拒绝采集，也不改变本层请求或像素。**图像调整滤镜仍未复刻，没有 Windows 或真实图像验收；这不是最终亮度、对比度效果已完成的声明。完整驱动仍未完成。**

## 原包证据与处理分层

[两架构取值证据](original-copy-evidence.json)固定原始 x86 SHA256 `84932a8593a78433b6e5abff40d1638b856d045de5612c657a71d589d0cab50b`、x64 SHA256 `e80564189ec99135be09c0b68fb3044b6fb8c11890472eaa269c5c2c47821735`。Acquire 请求九项属性，前七项为 X/Y 分辨率、X/Y 起点、宽高和数据类型，最后两项为0x180a/0x180b亮度/对比度。

原 x86 Acquire RVA0x6cc0 的复制段0x6ea6…0x6f18，只加载前七个VARIANT值，栈偏移0x80…0xe0；0xf0/0x100未进入采集配置。x64 Acquire RVA0x83b0的复制段0x8645…0x86ba同样只加载前七项，偏移0x108/0x120/0x138/0x150/0x168/0x180/0x198，未复制0x1b0/0x1c8。完整Acquire/流方法的静态对照沿用此前分析，没有看到这两项再次进入本层像素处理。该结论来自指令与数据流核对，未通过运行原厂DLL差分验证。

[M1130安装INF证据](filter-registration.json)补全了关键的处理层关系：HP1210FS.INF 的 M1130_WIA2.AddReg将 minidriver CLSID `73611158-2eb8-42cc-9f6d-32e27f15f5c9` 指向 m1130wia2.dll，并在 UI CLSID `4ba9ac30-f4d7-43bb-b9d2-aa3bd8588135` 下注册 ImageProcessingFilter CLSID `ae169625-6478-4a84-a425-71521609ec5b`，后者指向独立 HPImgFlt.dll。原INF只作为数据读取，没有执行注册或安装。

[Microsoft图像处理滤镜说明](https://learn.microsoft.com/en-us/windows-hardware/drivers/image/introduction-to-image-processing-filters)描述了用户模式驱动与独立处理DLL的分层，以及亮度/对比度和预览用途。结合原包指令与INF，可支持本轮对采集层的修正；尚未实现或验证HPImgFlt具体算法、预览、系统加载及整条处理链，不能据此宣称最终图像已经调亮或调整对比度。

本轮也[核对了四组原始不支持入口](original-unsupported-methods.json)：Escape、RawRead/WriteData、RawRead/WriteCommand、SetNotificationHandle/GetNotificationData、AnalyzeItem及GetDeviceErrorStr对应的 x86原方法确实直接返回E_NOTIMPL。当前默认适配保持这些返回，不能把它们任意替换成新功能；这一抽查也不等于已证明全部错误/平台行为等价。

## 代码与检查

[`wia_acquire.c`](../../../driver_reimplementation/native/wia_acquire.c)只取消了非零亮度/对比度拒绝条件，并记录处理边界。九项属性的读取、VT_I4检查与清理保持；原有分辨率、类别、格式、预算和硬件状态限制继续存在。属性发布/服务校验的-1000…1000范围未改；直接Acquire测试INT32极值是验证该入口不额外检查未使用的值，不是扩展属性合法范围。

[本地八项检查](host-result.json)通过优化与ASan/UBSan构建的采集、COM、已有端口和动作测试。流场景由88增至96，独立解码由39增至46：

- 既有brightness场景从预期拒绝改为成功，新增contrast、正反范围端点、INT32极值、RAW彩色旋转与BMP黑白场景。七个非零参数输出与各自零值基线作整文件逐字节比较，并经过独立解码。
- 新增亮度/对比度字段类型异常，仍在设备调用和输出前拒绝，全部九项返回值经清理。
- 默认COM入口另用三对参数与零值输出作整文件比较，保留回调、流、捕获快照和字符串引用清理检查。
- Pi验证器新增可选证据父目录、按当前测试清单记录场景数量，并在远端核对相同七组字节比较；没有改变固定Pi身份、普通用户、合成API或无设备操作范围。

[Pi摘要](pi-summary.json)及[SSH收据](pi-validation/20261126-190442-8054a1/ssh-result.json)：ARMv6/4字节指针、54份当前源码，三次编译及122次fixture运行全部wait0，SSH wait0，用时247.95秒。96个流场景、46个独立解码（26 BMP、20 RAW）、25个动作场景及既有COM/属性/树/硬件模型通过。普通uid1000，无root、USB、服务修改、真实文件删除或真实图像。

## Windows 构建与交付

[Windows静态核对](windows-audit.json)检查当前x86/x64 DLL与客户端：导出名/序号、系统导入和资源内容保持，与前一版客户端逐字节一致；没有TLS、延迟导入或可写可执行节。x64 DLL仍有140条展开记录、客户端1条，88个代码目标保留表覆盖或叶函数/尾跳转检查。没有执行PE，也未调用实际Windows展开接口。

| 产物 | 字节 | SHA256 |
| --- | ---: | --- |
| x86 DLL | 64000 | `3f2bec880ed98a7f13760a7d0a792bd2a6e79b0613111c87add6caa67a59ed95` |
| x86 客户端 | 5120 | `38c6c17c8ec557a09809e865371f1d6f2b2ff38d4d7106df38266ec3f6831677` |
| x64 DLL | 74240 | `f6f22edf9c82a9ffc87011614a3294103a64c6a21f8f21784b1313fcbfda0c84` |
| x64 客户端 | 6144 | `38411ffa11f1614c5651dfdc1c7c60abd67f5f1c06d80d25fdfcde199ebc6771` |

[源码与部分产物包](m1136-wia-processing-inputs-partial.zip)76个文件，含62份source材料及四个PE；211098字节，SHA256 `b7b69468a33caea48ca8347f5c16f7e8aca8a2ed4047dea66ae5829f6ae7dfa7`。[仅包内源码复建](source-only-rebuild/result.json)重建两架构DLL和客户端，四PE逐字节一致，不依赖原厂材料或执行PE。[构建说明](BUILD.md)明确保留滤镜、平台和设备限制。

[修改前177份输入](before-source-pins.json)、[七份代码/测试工具及四份文档差异](existing-source-changes.diff)、[当前全局清单](current-source-pins.json)和[最终核验](final-check.json)保留版本关系。此前报告和产物不改写。

下一处理组件已明确为原包注册的 HPImgFlt；本轮只提供原始注册事实及采集层兼容修正。完整处理滤镜、其他模式、真实扫描、Windows服务/DSM、SDK/UI与安装卸载继续开放，S07及全包目标不关闭。
