# TWAIN 文件传输与 BMP24 保存

已将原包FILE传输方式接入绑定数据源：现在可选NATIVE0/FILE1/MEMORY2，默认仍为NATIVE0。文件设置、Windows文件适配、24位BMP行写入及采集快照到文件输出的链路已有独立实现。**没有执行Windows PE、安装驱动或真实扫描；完整驱动未完成。**

## 已核对并实现的行为

[原包契约与来源](original-contract.json)及[保存调用指令](0001a950.asm)确认：ICAP_IMAGEFILEFORMAT只列BMP2，容器元素类型是INT16；保存调用固定传入LEADTOOLS格式6、24BPP、quality2。根据[LEADTOOLS格式定义](https://www.leadtools.com/help/leadtools/v17/main/api/dllaux/bmpfmt.htm)，6是未压缩Windows BMP。本轮不引入原厂或新的图像运行库。

[`twain_file.c`](../../../driver_reimplementation/native/twain_file.c)提供260字节TW_SETUPFILEXFER和文件取页。文件后端是显式可选项：绑定数据源开放16项能力和三种传输；既有固定/未绑定provider保持原配置，单独配置扫描参数但没有文件后端的provider仍为15项能力和两种传输。

保留了经指令核对的原包异常行为：

- SET允许状态4/5/6，按ANSI CP_ACP转换到UTF-16，立即以READ|WRITE、share0、CREATE_ALWAYS创建或截断目标，再关闭句柄。Format不验证，VRefNum不使用；实际输出仍固定BMP24。[原始设置与路径探测指令](0001adc0.asm)。
- GET/GETDEFAULT每次调用GetTempPathW及GetTempFileNameW（HPT、unique0），创建一个新空临时文件并更换内部目标；返回Format4（JFIF），却不回填调用者FileName，也保留VRefNum。[原始读取指令](0001aee0.asm)。这不能被解释为JPEG已实现。
- RESET只允许状态4，清空内部路径/恢复Format2，然后执行GET。OPENDS恢复空路径、Format2、默认NATIVE0。
- DAT_IMAGEFILEXFER/GET只允许状态6且已选择FILE1，成功返回XFERDONE、进入7；ENDXFER/reset/close仍负责释放单独的采集快照。取页本身不重新采集。

[`twain_bmp.c`](../../../driver_reimplementation/native/twain_bmp.c)独立写入14字节文件头、40字节位图头及按4字节对齐的bottom-up BGR行。RGB交换通道，Gray将同一强度复制到B/G/R；填充清零、源padding不进入像素。格式遵循[Microsoft位图存储说明](https://learn.microsoft.com/en-us/windows/win32/gdi/bitmap-storage)。输出固定24位，与原保存参数一致；文件元数据及所有输出字节尚未与实际原厂SDK结果作运行差分。

编码器只需要一行临时缓冲区，按现有源步长限制至多49152字节；不会另分配一整页BMP。源页上限仍为64MiB，Gray展开后的文件可更大；前端采集的行数、分辨率及整页内存预算限制没有解除，不能因此称完整高分辨率或大页支持。

[`twain_file_win32.c`](../../../driver_reimplementation/native/twain_file_win32.c)使用同步WriteFile。已知成功短写从确认的偏移继续；失败、零写入或越界计数立即停止，不自动重发失败块。写入失败后可能留下部分文件；已知关闭成功时保留状态6和快照。CloseHandle或HeapFree失败时保留相关资源并隔离本模块实例，不重复释放、删除文件或继续I/O。

严格有界字符串检查、错误码归一化，以及对原包忽略的关闭/释放失败进行隔离，属于当前实现的明确边界；不是完整异常路径等价证明。原包SDK编辑、磁盘换入、UI、线程与取消时机，以及当前同步EnableDS采集和原包等待图像时机的差异仍未复刻。

## 验证及版本

- [最终本地15项检查](validation-20261126-142623/result.json)：优化与ASan/UBSan分别通过既有核心12组、参数12组、原生DIB12组、文件15个场景（正常场景含12组检查）及完整绑定14个场景。
- 文件场景覆盖Gray/RGB、设置/读取异常行为、4..7状态、三种传输方式、短写、首块/部分写入/行写入失败、零/错误计数、路径转换/创建/临时文件/内存失败和关闭/释放隔离。绑定场景实际连接本项目ASP采集、像素重组、TWAIN和文件编码代码；API与像素全部合成。
- [独立BMP解码](../../../test_twain_bmp_reference.py)用现有Pillow12.2.0验证192例颜色、方向、尺寸、DPI和填充，并核对首个sink失败后不继续输出。另保留192例DIB解码及12,917例坐标数学对照。未读取私人图像或安装新依赖。
- [最终Pi结果](pi-validation/20261126-142751-5e9396/ssh.stdout)：ARMv6、4字节指针下，原生/参数/既有核心各12组、文件15个场景、绑定14个场景通过；五次编译、32次fixture运行、SSH wait均为0，用时178.43秒。普通uid1000，无root、USB、服务修改、Windows PE或真实扫描。
- [官方头文件核对](header-oracle/result.json)：14个公开结构、SetupFile的256/258字段偏移、文件triplet、传输方式及FILEWRITEERROR22通过。固定官方TWAIN1.9头文件摘要沿用之前版本。
- [当前源码/Pi/PE核对](revision-verification.json)：绑定DS33280字节，SHA256 `6249a5ff4afc83431423634a2db12add702c705095519fc9c6b924e730000f14`；未绑定DS15360字节，SHA256 `8ed63744d32cca9c7449c1c8201772a997ddea87844eacdbe8ec07fcb60c57b7`。仍只有DS_Entry/序号1、stdcall尾声，无CRT/原厂库、自动入口、TLS、延迟导入或可写可执行节。绑定版仅新增三个KERNEL32路径/编码API，共29个系统导入。客户端4096字节及此前摘要不变。
- [仅源码独立复建](independent-source-validation/result.json)：从ZIP的47个source文件重建两个DS和客户端，三个PE逐字节一致；包内15项检查通过，不依赖原厂材料或执行PE。

首轮[本地检查](validation-20261126-142319/result.json)及[Pi版本](pi-validation/20261126-142406-71082a/ssh.stdout)保留。其后补充了释放失败及部分/行写入失败处理。首轮[Windows交叉链接错误](windows-x86-a-failed/link.stderr)发现数组初始化产生外部memset；改为显式清零循环后，最终构建保持无CRT。失败记录及对应源码未覆盖。

[源码及测试包](m1136-twain-file-partial.zip)64文件、130847字节，SHA256 `f02233e65e6f020265425664a83678247d23f0c73cb9b47788ba0df43e664fb6`，含47个source文件、完整GPL文本、构建定义、PE及证据摘要；[构建与使用说明](package/BUILD.md)明确SET截断及GET临时路径副作用。包不含原厂二进制或反编译源码。

[原文件基线](before/source-pins.json)、[现有文件差异](existing-source-changes.diff)与[当前源码清单](current-source-pins.json)可审阅。共享核心变化后，旧报告/ZIP仍指向历史源码，未改写历史摘要。

[环境检查](windows-discovery.json)只确认UTM已安装，PATH中没有Wine/QEMU命令，未证明存在可用Windows环境；没有启动虚拟机或安装软件。Windows/DSM实机、独立实扫与纸面、完整颜色/单位/插值/大页、UI/WIA/SDK、安装卸载、并发恢复和x64仍需完成。原稿状态与Windows环境信息尚未确认；S05/S06和完整目标继续开放。
