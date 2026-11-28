# 原预览顺序与锐化补偿

本轮按原驱动修正预览生成顺序，并接入逐条锐化高度补偿。完整驱动目标保持开放。

## 原代码决定的顺序

[实际 CopyBitmapToPreview 与 Apply 复制前缀](copy-order-trace.json)的 8 次观察确认：原 `M1130.ds` 10027500 调用 fit/Copy/Size，把 master 的未编辑图像存入 +0x3c8，再复制到窗口；编辑更新会先从这份缓存重新复制。10013e60 的选择图像路径先调用 CopyBitmapToPreview，再调用 Apply 包装器。以前“编辑完整原图后再 fit”的流程会改变非线性颜色与空间滤波结果，不能保留。

当前窗口先从独立保留的物理原图按原 fit 规则生成未编辑缓存，再执行前处理和有序编辑。DIB 保留编辑后像素，不再以图像滤波器做末尾二次 fit。窗口使用独立 source/destination 尺寸绘制，选区根据实际显示矩形映射。另执行了原 SDK [默认居中初始化片段及矩形函数](centering-reference.json)，240 份参考经该函数重新生成后 [字节不变](UI-regeneration-audit.json)；窗口的一像素内边框属于当前独立布局。

原 `Ltwvc15u.dll` 的 SetZoomMode(0) 是窗口显示 fit，使用 Win32 MulDiv 取整，与缓存的双精度截断规则不同。[原 SDK 决策对照](zoom-reference.json)执行该分支，并以明确的 OS fixture 提供窗口状态和 MulDiv；[Microsoft 的 MulDiv 契约](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-muldiv)规定最近整数及半整数取整。[LEADTOOLS 的接口说明](https://www.leadtools.com/help/leadtools/v18/main/clib/lbitmapwindow__setzoommode.html)也区分显示 zoom 与图像像素；本次数值及枚举依据给定 v15 二进制。非法、零尺寸及 MulDiv 溢出不发布有效显示尺寸。

## 补偿与拥有关系

`scan_preview_sharpen` 计算原规则：preview、有 master、当前目标高度小于 master 且请求类型不是 Palette8 时，采用 `truncate(level * sqrt(target/master))`。除法、正确舍入平方根和乘法均保留 binary64 行为；不能用整数平方根捷径，因为前轮已观察到 216 个反例。当前纯整数数位恢复只用于生成正确舍入的 double 平方根，不改该浮点取整规则。

`spe_master_plan/prepare` 接收缓存及独立 master 高度；原 `spe_full_*` ABI 保留，默认输入高度为 master。先验证完整用户记录，再追踪每个旋转后的高度，在执行副本中调整每条锐化值，随后规划真实工作区。用户原级别、重复记录、Source/worker 快照及最终采集保持原职责。Palette8 请求即使使用 RGB 预览仍跳过补偿；最终采集不调用该预览补偿。

缓存、编辑输出、空间工作区及 DIB 均由窗口跟踪。失败时清理或保留未知所有权并隔离，成功释放所有临时图像后才发布可绘制状态。每次从保留原图重建，不额外扫描，不累积失真。

## 已完成验证

- [参数参考](level-reference.json)：37,710 组输入，包含全部 2,001 级别、没有 master、Palette8 例外和精度反例。实际执行原 Apply 的高度分支、sqrt 和 ftol，150,840 字节，SHA256 `dc4f7716b04a3998e044836b234675f9969f227da92b9186978c503d91b76f95`。
- [master 预览参考](preview-reference.json)：1,920 例，纵向、窄图、旋转后及多次锐化、正负/零级别、四请求格式、两种来源、Native/MEMORY 和多种 master 高度；2,880 次原参数分支、714 次原 SDK 锐化。1,236,480 字节，SHA256 `bc5e8ba926acf2a7cce3df8f95151bab73f2c0a73a33188d01d7d19d1bf6fd36`。
- [当前显示参考](UI-reference.json)：240 份缓存后编辑的 DIB 与绘制位置/源目标尺寸，涵盖方向、实时亮度/对比度、颜色、饱和度、锐化和 31×47 纵向图。459,904 字节，SHA256 `b1fc75c720e542e6017292c7bca60d8d57770d06085899926e2934aef8abcf2f`。
- [viewport 决策](zoom-reference.json)：1,500 组原 SDK 分支输出，包含边界、退化尺寸和 OS MulDiv 溢出。缓存 fit 及窗口 fit 的规则分别保留。
- [当前主机](host-20261128-042506-325c59/result.json)：21 个方法通过，含优化/ASan+UBSan、每构建 1,485 个绑定场景、全部新向量、旧 768 预览及最终传输参考。旧源数据保持，旧 UI 参考由上述 fit-first 参考明确替代。
- [当前 PE](PE-20261128-042943-690f75/result.json)：x86/x64 数学 DLL 和绑定 DS 共 111,892 次私有调用，检查参数/像素、全宽指针、栈、非易失整数/XMM、FPU 控制字及保护区，没有执行 OS 导入。
- [当前交叉构建](windows-checkpoint.json)：16 构建、18 产物通过。相对前轮两份绑定 DS 和两份 preview 数学 DLL 改变，其余 14 份相同。

[Pi 验证](pi-20261128-043042-327098/result.json)通过：809 条命令、7 份 ELF，O0/O2 参数、master 预览和 viewport，356 个界面场景、240 份显示和 192 份最终传输参考。所有命令 wait0、stderr0，SSH wait0/stderr0，用时 590.772 秒；普通 uid1000，无 USB/服务/文档操作。

[源码包隔离](source-rebuild-result.json)通过：215 文件源码包、102 个测试方法、18 份 PE 独立重建且字节一致。包大小 2,536,349 字节，SHA256 `f80c6f2caf48ef5a0dcd0b571e619524061a71a43269d23d9ac813716e55ce6c`。

## 证据范围与未完成项

原参考执行给定 DS/SDK 的 fit、参数、转换、滤波和有序操作；位图储存、GUI、堆、TLS、clip、状态回调及部分 OS/CRT 为明确 fixture。没有执行整个原 Apply、完整原 UI、SDK 加载/卸载或原 SDK ABI。FPU 参考环境为 0x027f。DIB/绘制参数正确不等于已验证真实 Windows/GDI 的最终屏幕像素。

基线为上一轮 656 项索引。上一轮 1,827 份证据和更早冻结证据应保持不变。新增 12 项源码/测试/参考输入，当前计划索引 668 项。源码包只包含源码与合成参考，不打包原厂 DLL。

输出缩放、原完整界面/本地化、多图、Windows 原生/GDI/非敏感真实扫描、完整 SDK/WIA/内核、打印其余模式、安装/回滚及整个驱动继续开放。本轮未访问 USB、扫描床文档、修改服务或操作 VM。
