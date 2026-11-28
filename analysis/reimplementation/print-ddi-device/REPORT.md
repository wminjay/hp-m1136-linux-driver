# 打印设备基础：私有 DEVMODE 与 PDEV 生命周期

本阶段新增独立 C 设备层和 Win32 适配，不是完整 SD 替代或可安装驱动。基线提交为 `245d6ddb0fa955e2b0059e230941ce2d16e60ce6`。旧打印编码、GC 接口及扫描生产代码均未修改；前阶段未解决的 GC 差异继续保留。

## 实现结果

`print_ddi.c/.h` 提供 `DrvEnableDriver`、`DrvDisableDriver`、`DrvQueryDriverInfo` 三个原名称/序号（7/6/8），并通过表公开六项 DDI：EnablePDEV、DisablePDEV、CompletePDEV、ResetPDEV、EnableSurface、DisableSurface，索引顺序为 0/2/1/7/3/4。原 SD 的表有 24 项，本轮不广告其余入口。

设备对象独立保存完整私有 DEVMODE、UTF-16 逻辑地址、能力、调色板和位图。解析 W DEVMODE 的 size/extra、私有扩展偏移和版本标记，合并 `OrSdFlags`，还原分辨率、几何、颜色选择、文字能力与三份字体。保留原 Arial 记录覆盖 Courier 后的终止符后残留。份数采用有符号 16 位语义，0/-1 可以创建设备；这不表示后续作业编码接受非正份数。

CompletePDEV 之前不启用主表面。主表面使用 GDI 管理的 top-down 24bpp 位图，关联 hooks=0，让 GDI 完成标准位图绘制；这与原设备表面和原渲染 hooks 不同。设备所需六种 hatch 图案由独立实现提供，8×8、1bpp、DWORD 行步长，缓冲区由 PDEV 持有到位图删除。原 SD32 在本组观察中返回六个空 hatch 槽，不能把新图案称为原图案逐字节复刻。

创建失败按已取得资源回退；表面关联失败先删除新位图。资源删除失败时保留 closing 对象及存储，避免释放仍被 GDI 引用的像素。私有核心可重试 dispose；公开 void 禁用入口不提供删除失败重试协议，持续 API 失败仍可能保留资源。ResetPDEV 目前只处理设备身份及空逻辑地址的独立复制，没有迁移活跃作业或页面。

## 原指令与公开 ABI 依据

原 SD32 为 `extracted/drv32/HPM1210SD.DLL`，262144 字节，SHA256 `54d1114392f917d0b25fa6e39e23b16b85b104e968a2aba43d84e98ea8db83aa`。`original_device.py` 在有界 x86 模拟器内运行原 EnablePDEV RVA15220 和 DisablePDEV RVA154e0，导入 API 使用显式合成夹具；不是 Windows 装载器或真实打印机。原代码未改写，IAT 按夹具解析；检查 stdcall 栈、非易失通用寄存器、输入不变和分配退休。

160 份合成 DEVMODE 覆盖五档 DPI、四种私有标志、四种颜色选择及两个注册表覆盖值。公开字段比较为 GDIINFO 前 280 字节、DEVINFO 前 292 字节；句柄及架构指针区域分别验证，不把 32 位句柄字节复制到 64 位。额外原指令观察确认份数 0/-1 原样保存。160 份结果和这两个边界均已重新生成一致。

公开 SDK 10.0.19041.0 的 winddi.h（SHA256 `2e34ca6d2ca84ee908274ce360940ca91db7fd056952ed638733961d107311aa`）用于 x86/x64 各 198 项结构大小、对齐、偏移和字段大小断言。SDK/WDK 头文件只作为本地参考，不进入生产模块或源码包。原 SD64 表与布局做过静态定位，本阶段没有原 SD64 的原生 PDEV 差分。

微软规定 [DrvEnableSurface](https://learn.microsoft.com/en-us/windows/win32/api/winddi/nf-winddi-drvenablesurface) 返回的主表面须先关联；[EngCreateBitmap](https://learn.microsoft.com/en-us/windows/win32/api/winddi/nf-winddi-engcreatebitmap) 允许驱动提供像素存储，也可由 GDI 分配；[EngAssociateSurface](https://learn.microsoft.com/en-us/windows/win32/api/winddi/nf-winddi-engassociatesurface) 的 hooks 需对应实际实现。本轮仅采用上述标准位图基础。

## 实际验证及其范围

| 平台/方法 | 实际结果 | 范围 |
| --- | --- | --- |
| 本机 O2、ASan+UBSan | 两版各 160 份原能力表对照及 113 项边界/失败场景通过 | 同一生产设备核心，GDI/注册表为替身 |
| Pi ARMv6/ELF32，GCC O0/O2 | 两版同上通过 | uid1000，临时目录；无 root、服务修改、USB 或打印 |
| SDK x86/x64 编译断言 | 每架构 198 项通过 | 公开数据布局，不等于原生 x86 运行 |
| WinPE x64 模型 | 同上 160/113 通过 | 实际 Windows Heap，GDI 仍为替身 |
| WinPE x64 自身 DLL + 系统 GDI | 80 个 PDEV、480 个 hatch 位图（每实例六句柄不同）、1 对 ResetPDEV；560 次已退休句柄检查通过，退出0 | 真实 Heap/调色板/位图调用，无注册的 HDEV，无 spooler |
| 隔离源码包重建 | x86/x64 DLL+EXE 共4个PE逐字节重建一致 | x86仅构建；不含原厂DLL、SDK头、VM或用户图像 |

每版模型记录 566 次分配及 guard 检查、1302 个位图、186 个调色板。113 项覆盖创建分配/调色板/各 hatch 失败、主表面创建和关联失败、删除失败及保留后重试、短缓冲/别名拒绝、份数0/-1和独立实例/Reset地址所有权。图案像素只在这些模型中核对。

WinPE 首两次运行退出1：最初适配器先向 GDI 请求存储，再调用 EngLockSurface 复制 hatch；该调用返回空。第二版分离诊断表明调色板/位图可创建，EngLockSurface 在取得显示 DC 前后都返回空，LastError均为0；旧错误6来自无真实打印机句柄的 GetPrinterDataA 查询，不能归作锁定的错误码。

第三版改为直接传入 PDEV 自有图案缓冲，80/480创建通过；GetDIBits 仍返回0/LastError0。第四版另检查同设备六句柄不同，并在 DisablePDEV 后对480个位图和80个调色板调用删除：全部失败，符合已经退休，未发现可再次删除的残留资源。它不能证明真实 GDI 绘制的像素正确。完整日志保留在测试机 RAM；本地 `windows-observation.json` 是 CUA 屏幕人工转录，未冒充导出的原始 guest 日志。

最终实际运行的 x64 DLL 为11264字节，SHA256 `1677c07c66f8a642eeb5057eda693bf97c595b49f2059f2c66f2c546493d8d47`；客户端43520字节，SHA256 `f4273ae49caa5c14e153cfdb3f9cdf9e975cbda4ba62cf67c1f0f9747fea4795`。早期编译/比较/Windows失败均保留，未覆盖成成功。隔离 VM 仍未接受 EULA 或安装 Windows，结束时关闭自建命令窗口并恢复原 ISO；原暂停 VM 未操作。

## 未完成门槛

当前解析器只接受正尺寸、DPI1…65535及24bpp总存储不超过UINT32_MAX的受限配置；没有完整原 DEVMODE 默认/验证/合并、纸张方向缩放等参数入口。字体/能力表160项对照不是全部设置组合。图案原生读回和系统注册后的主表面关联仍未通过，不能把模型的 EnableSurface 成功计为 Windows 实际表面运行。

StartDoc/StartPage/SendPage/EndDoc、生产24bpp到单色光栅转换、既有PJL/ZJS编码核心接线、原FED/渲染hooks、完整Reset作业迁移、其余原导出和注册/INF/签名/安装/spooler均未完成。本轮没有真实设备输出、扫描 START 或纸面验收。下一步接入文档/页面生命周期、明确输出失败语义及受限渲染到作业核心，再争取系统注册与实际打印验证。P01/P02和整个驱动目标继续开放。
