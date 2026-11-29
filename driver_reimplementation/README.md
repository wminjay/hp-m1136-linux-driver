# Windows驱动功能复刻：独立核心

**最新导出增量：** [INFO只读查询、参数验证与导出暂存](../analysis/reimplementation/twain-export-staging/REPORT.md)分开队首信息与实际取页，修正无效MEMORY头和state6清理顺序；独立Source区分预取与已导出计数。完整原导出/SDK/异常、Windows原生、非敏感实扫及整个驱动仍未完成。

**最新 pending 增量：** [原状态/Count 分支与 RESET 保留所有权](../analysis/reimplementation/twain-pending-compat/REPORT.md)接入两个 TWAIN 前端，修正异常 END 的退休、RESET 后保留图像与模块寿命。完整导出/SDK/活跃异常、Windows原生、非敏感实扫及整个驱动仍未完成。

**最新共享设置流程：** [格式/分辨率提示、面板编辑重置与保留页Accept](../analysis/reimplementation/twain-setting-transitions/REPORT.md)已接入实际窗口，支持取消回退、确认后清空、共享上下文300dpi预览及逐页格式转换。M1136平板上下文不宣称ADF，仍150dpi预览并在Accept重扫；完整SDK/UI、共享ADF硬件来源、Windows原生、非敏感实扫及整个驱动仍未完成。

**最新预览传输接线：** [保留预览图像到 pending 与逐页传输的桥接](../analysis/reimplementation/twain-preview-transfer/REPORT.md)将每页编辑/ROI交给实际最终转换，并处理 ENDXFER、RESET 和取消时的已知所有权。平板正常 Accept 继续重扫；完整原共享ADF、异常/SDK/UI、Windows原生、非敏感实扫与整个驱动仍未完成。

**最新扫描图像列表接线：** [追加、当前索引、弹出、释放及New Scan清空](../analysis/reimplementation/scan-image-list/REPORT.md)新增独立无分配列表核心，并接入当前平板预览所有权。3070步原指令参考包含NULL项、非尾选择、头部弹出和清空；释放未知时隔离且不重试。共享多图UI/传输、每图编辑、原分配器/完整ABI、Windows原生/实扫及整个驱动仍未完成。

**最新选中图像区域接线：** [首次归一化、独立选中/默认选区及预览元数据](../analysis/reimplementation/selected-image-region/REPORT.md)保留EndPage物理mils，工作线程发布后由窗口保存；Layout、Size、鼠标映射与最终请求使用当前图像选区，关闭后恢复全局选区。144份原选择、672份原Layout及当前验证见报告。完整多图/原界面、全部SDK异常/ABI、Windows原生/实扫及整个驱动仍未完成。

**最新像素裁剪与预览接线：** [四格式原行拷贝、EndPage几何及零尺寸fit回退](../analysis/reimplementation/scan-crop/REPORT.md)新增独立无分配裁剪核心，预览在后续颜色、缩放和编辑前裁剪；隐藏平板最终传输保留原线程的无裁剪分支。2240组像素、360组物理坐标、1750组接收几何和64份新预览参考及当前验证见报告。此前实际bitmap拷贝缺口已推进；选中图像的完整坐标生命周期、多图、完整SDK/界面、Windows/实扫和整个驱动仍未完成。

**最新原始选区接线：** [Size原始有符号ROI、Layout GET回绕与扫描端点](../analysis/reimplementation/twain-layout-roi/REPORT.md)已接入源接口及窗口，轻微越界经过原除十/床界限幅后可完成合成传输；排队和重开保留原始选区。验证及源码包见报告。原SDK包装层对负像素起点的拒绝、内核裁边已执行，但实际bitmap拷贝和完整裁剪/多图路径仍未复刻；Windows原生、实扫和整个驱动仍未完成。

**最新Size宽高接线：** [54控件宽高输入、原数字tracker/物理缓存与比例生命周期](../analysis/reimplementation/twain-size-ui/REPORT.md)已接入当前窗口。22624份原提交、2300份tracker、336份比例、512份新界面参考，本机21+2方法/每构建2364场景及172476次PE调用通过；Pi930命令/9 ELF/899界面流程、265文件源码包117方法/18 PE重建通过。越界逻辑结果独立保留，源接口仍为最后有效ROI；原后续裁剪/越界语义、完整Size/UI、多图、Windows/实扫与整个驱动仍未完成。

**最新原Size文本解析：** [默认C UTF16数字前缀、指数与原扩展精度转换](../analysis/reimplementation/twain-size-parser/REPORT.md)已独立实现。9202份原CRT值、本机优化/检测、36748次PE调用、Pi O0/O2及251文件源码包的2方法/4新PE逐字节重建通过；既有110方法/18 PE按未变源码复用，本轮未重跑。新文本/尺寸核心尚未接入窗口；tracker、扫描边界、完整Size/UI、Windows/实扫及整个驱动仍未完成。

**最新尺寸绑定修正与独立输入核心：** [实际DDX/SetRotation、只读Output与原Selection失焦数学](../analysis/reimplementation/twain-size-edit/REPORT.md)修正上轮points方向误判，新增独立输入核心。14848组绑定尺寸、13408组原失焦结果、19712组读数，本机14方法/每构建1837场景及169730次PE调用通过；Pi的387条命令/5 ELF/372个界面流程及242文件源码包110方法/18 PE逐字节重建通过。新核心尚未接入窗口/采集；文本解析、完整Size/UI、多图、Windows/GDI/实扫与整个驱动仍未完成。以下旧阶段数字及描述保留当时状态，本段和新报告给出当前纠正。

**最新四单位尺寸显示：** [原英寸/cm/points/pixels、17位小数规则与52控件窗口](../analysis/reimplementation/twain-output-dimensions/REPORT.md)已接只读Selection/Output显示。4096组原尺寸、6013组原CRT字符串、19712组读数、本地12方法/每构建1837绑定场景及56888次当前私有/绑定PE调用通过；Pi 的381条命令/372个界面流程/240份预览参考、232文件源码包108方法/18 PE逐字节重建通过。完整Size编辑、原完整界面/本地化、多图、Windows/GDI/实扫及整个驱动仍未完成。

**最新最终输出合并缩放：** [百分比与 DPI 合成一次重采样、46 控件及预览跳过](../analysis/reimplementation/twain-output-scale/REPORT.md)已接采集与设置窗口。5,828 组原始维度、336 份最终参考、本地29方法/每构建1,829绑定场景及11,678次私有PE调用通过；Pi 的703条命令、672份参考，以及222文件源码包105方法/18 PE逐字节重建通过。原完整输出尺寸显示/界面、多图、原生 Windows/GDI/实扫、SDK/WIA/内核/打印/安装及整个驱动仍未完成。

**最新原预览顺序修正：** [fit 缓存后编辑、原锐化高度补偿和 viewport 绘制](../analysis/reimplementation/twain-preview-sharpen/REPORT.md)已接设置窗口，保留 master 与用户记录。原完整图像先编辑再 fit 的顺序已替换；旋转后只缩放绘制矩形。当前数学、master 预览及 240 份 DIB/绘制参考、本地优化/检测与两架构私有 PE 通过；Pi 的 809 条命令及 432 份参考通过；源码包的 102 个隔离方法和 18 PE 字节一致重建通过。输出缩放、原完整 UI/多图、原生 Windows/GDI/实扫与完整驱动继续开放。

**最新有序空间编辑接线（验证中）：** [锐化与镜像/旋转/对比度/饱和度逐条执行](../analysis/reimplementation/twain-edit-pipeline/REPORT.md)已接保留原图预览和最终采集，44 控件窗口提供锐化。1,944 组顺序、768 组预览、96 组三传输及 16 张显示图通过原组件对照；本地 27 方法、每构建 1,469 绑定场景及双架构私有数学 ABI 通过。原版预览高度补偿仍待接入，当前候选不能视为完整预览等价；Pi 的 1,855 条命令、1,469 绑定场景和 288 份参考图像通过；阶段源码隔离发行仍待完成。输出缩放、原完整 UI/多图、Windows/实扫和完整驱动继续开放。

**饱和度与有序颜色编辑：** [整数饱和度、42 控件窗口与预览/最终采集](../analysis/reimplementation/twain-saturation/REPORT.md)已实现对比度和饱和度按记录顺序执行，显式零值保留原整数往返。4,020 组原版对照、630 组顺序向量和本地 1,354 场景优化/检测通过；Pi、当前 PE 和源码隔离结果见报告。锐化、输出缩放、完整原界面/多图、Windows 原生/实扫及完整驱动验收继续开放。下方保留历史阶段记录。

**灰度亮度色表修正：** [Native/FILE 的索引、色表及重采样](../analysis/reimplementation/twain-edit-order/GRAY-CHECKPOINT.md)已通过原版 SDK、本地和 Pi 检查；MEMORY 保留索引处理契约。完整编辑、原完整界面/多图、原生 Windows/实扫及整个驱动继续开放。

**反相/RGB 阶段验收进行中：** [有序记录、独立窗口、原图重算及最终颜色处理](../analysis/reimplementation/twain-edit-order/COLOR-CHECKPOINT.md)已通过本地回归、原版组件/图像、双架构预览指令和 Pi 检查。灰度色表后续修正见上；锐化、饱和度及输出缩放仍不支持，原生 Windows/实扫及整个驱动仍未完成。

**最新预览编辑增量：** [未编辑原图缓存与实时亮度/对比度/显示类型](../analysis/reimplementation/twain-live-preview/REPORT.md)已接当前独立窗口；预览采集保存未编辑Gray8/RGB24，重算使用独立缓冲，方向/选区继续保持物理坐标。原黑白预览为8位阈值色表，256色预览为24位RGB，不能用最终传输格式替代。完整有序编辑/颜色/反相/锐化/饱和度、输出缩放、原完整界面、Windows/实扫、SDK/WIA/内核/安装及整个驱动仍未完成。

**2026-11-27 方向与比例功能：** [原旋转/镜像、选区和比例约束接线](../analysis/reimplementation/twain-orientation/REPORT.md)覆盖四种像素格式、三种传输、八种方向及高 DPI 后的排列，预览从独立保留图重建，最终采集采用不可变方向快照。补齐自由/固定比例切换与方向切换时的鼠标捕获结束，并隐藏无效/极薄预览的选区。**完整编辑列表、未编辑原图与实时编辑、输出尺寸/缩放、多图、原生 Windows/实扫、SDK/WIA/内核/安装与整个驱动仍未完成。**


**2026-11-27 扫描选区与尺寸增量：** [原选区几何与独立窗口接线](../analysis/reimplementation/twain-selection/REPORT.md)新增预览边框拖动、八个缩放手柄、保持物理宽高的移动及英寸尺寸输入。提交只在空闲状态更新选区，最终扫描按原规则逐端点除十截断。当前覆盖未旋转/未镜像/自由比例；原完整编辑、比例约束、旋转镜像、Windows 原生/实扫、SDK/WIA/安装与整个驱动仍未完成。


**最新主设置接线增量：** [ShowUI 主窗口、独立预览所有权、Accept/Cancel 与三传输](../analysis/reimplementation/twain-settings-ui/REPORT.md)已进入绑定 DS；预览用整床150dpi，保持用户区域/选定 DPI，完成后不发 XFERREADY。Accept 启动最终扫描。当前界面提供四格式、DPI、亮度/对比度和色表，原完整编辑页/选择工具、布局与本地化仍开放；Windows/实扫及完整驱动未完成。


**最新预览准备增量：** [原尺寸计算、缩小及统一四格式预览准备](../analysis/reimplementation/scan-shrink-preview/REPORT.md)已有纯 C API 与独立 x86/x64 DLL，保持源页面/色表不变。该组件尚未接入绑定 DS 的主设置/预览窗口；真实预览采集、图像所有权与接受流程、Windows/实扫及完整驱动继续开放。


**2026-11-27 原生进度窗口增量：** [modeless 进度、指示器与取消](../analysis/reimplementation/twain-progress-window/REPORT.md)已接采集、MEMORY 和事件后端。窗口与 worker/page 分别持有模块计数引用，close/disable 在资源收尾后销毁窗口。原指令、双架构、454 绑定、35 窗口场景及 Pi/源码证据见报告。真实设置/预览、窗口视觉/居中/本地化、Windows 与实扫、完整 SDK/发行及完整驱动仍开放。

**最新模块引用保护：** [异步工作、结果、页面及异常资源的计数引用](../analysis/reimplementation/twain-module-lifetime/REPORT.md)已接绑定 DS，用 worker 实际地址取得自引用，正常清理后归还，未知句柄/页面/GDI 状态继续保留。32 真实线程、450绑定场景、双架构 ABI/计数模型、Pi/源码见报告。**原生 Windows/DSM 卸载、真实界面、完整 SDK/实扫/WIA/内核/安装及整个驱动仍未完成。**

**最新异步绑定采集：** [线程私有 Source、结果发布、取消及关闭](../analysis/reimplementation/twain-async-capture/REPORT.md)已接生产绑定前端。EnableDS 不再等待整次获取，完成消息带代次；应用线程确认 worker 结束后接管页面/缓存并通知 DSM。22 实际线程场景、450绑定回归、双架构回调和 Pi/源码证据见报告。**真实界面、原生 Windows/DSM/模块生命周期、完整 SDK/多图、实扫/WIA/内核/安装及完整驱动仍开放。**

**最新 DSM/事件接线：** [DSM_Entry 通知、身份快照、原事件与重入规则](../analysis/reimplementation/twain-dsm-events/REPORT.md)已接两个前端；0x108a 通知 DSM 并保留 TWMessage，消费的界面事件才返回 DSEVENT/TWMessage0，DisableDS 接受5..7。620 原 x86/80原 x64案例、当前两架构 PE 调用、450绑定场景及 Pi/源码证据见报告。**现有采集仍同步，真实 UI/预览、异步扫描、SDK/WIA/Windows/实扫/安装及完整驱动仍未完成。**

**最新 MEMORY 修正：** [行对齐、保留调用方填充、指针/HGLOBAL 及逐行进度/取消](../analysis/reimplementation/twain-memory-transfer/REPORT.md)已接共享核心与两个前端，Gray/RGB/Palette 返回四字节行宽，BW 复制完整对齐行。192 组原指令对照、18 组 C 检查、56 次独立解码、450 绑定场景、204 次完整传输及 Pi/源码重建见报告。正常完成仍由 ENDXFER/reset/close 释放源持有快照；新观察回调尚未接真实 UI。**完整驱动未完成，Windows/实扫、SDK/UI/WIA/内核和安装卸载回滚仍开放。**

**最新 Palette8 采集接线：** [索引转换→缓存→亮度→缩放→对比度及三传输](../analysis/reimplementation/twain-indexed-capture/REPORT.md)已进入绑定采集器，保持三块缓冲区和页面所有权，identity 在转换时重读系统色，恢复0/1/2/3像素选择。51 组图像/147能力/64DIB原指令证据，396绑定场景、完整字节解码、Pi与源码构建见报告。**完整驱动未完成：真实 UI/预览、完整 SDK/ABI/CRT、原生 Windows/实扫、WIA/内核/打印剩余模式及安装卸载回滚仍开放。**

**此前索引帧组件：** [scan_indexed_frame 的整帧转换与色表感知缩放](../analysis/reimplementation/indexed-frame/REPORT.md)将原构造器/量化器和共享样条连成帧级处理，保留灰阶检测及抖动状态顺序。48 转换/192 完整原缩放、Pi、两架构 CPU 和源码包见报告。当前接线状态见最新报告。

**此前自适应色表组件：** [scan_adaptive 的 exact/RGB555/identity 构造器](../analysis/reimplementation/adaptive-palette/REPORT.md)提供独立纯 C 的完整色表、抖动条件与可选匹配表；112 组原指令对照、Pi、两架构 CPU 与源码重建见报告。当前接线状态见最新报告。

**此前索引量化组件：** [scan_indexed 的色表、最近色与 mode1 量化](../analysis/reimplementation/palette-quantize/REPORT.md)提供固定/web/任意色表和可选自适应匹配表快照，保留原桶缓存、标志筛选、并列优先与跨行误差。2,500 最近色、120 图/1,191 行及误差数组对照通过，Pi/两架构 CPU/源码包见报告。当前接线状态见最新报告。

**此前调色板初始化增量：** [web/fixed/identity 与系统保留色](../analysis/reimplementation/twain-palette-init/REPORT.md)已接共享 EnableDS 顺序和两个前端的 GDI 读取。保留原系统表缩短后部分 GetColors 覆盖、fixed 尾部和 Index 字节，DC 释放失败停止盲重试。259 组受限原初始化/SDK 对照、15 组合成测试和 Pi/源码构建见报告。当前接线状态见最新报告。

**此前 TW_PALETTE8 查询增量：** [缓存查询与独立预览快照](../analysis/reimplementation/twain-palette-query/REPORT.md)已接共享核心；GET 按预览/default/system/web 选择，保留原状态检查时机、Index 字节和不支持消息 CC0。659 组受限原指令对照与 15 合成案例结果见报告。当前接线状态见最新报告。

**此前对比度采集接线：** [source-owned 调色板、缩放后处理与编码](../analysis/reimplementation/twain-edit-palette/REPORT.md)把独立 SDK LUT 接到采集终态后；BW/Gray 的调色板由源复制并持有，原生 DIB 与 BMP24 展开使用它，MEMORY 索引保留，RGB 修改分量。内部编辑入口不新增原包未支持的 ICAP_CONTRAST，也未提供真实 GUI。240 绑定场景、所有权/原分支/解码与 Pi/源码重建见报告。当前接线状态见最新报告。

**最新 SDK 对比度组件：** [scan_contrast 的 LUT、signed 转换、标量行与调色板处理](../analysis/reimplementation/scan-contrast/REPORT.md)提供无浮点依赖、无分配/I/O 的独立 C API，非线性曲线按原二进制常数导出整数拐点，保留原分段取整。2,169 LUT/168 palette 参考边界、Pi/两架构和源码交付见报告。**尚未接 UI/采集，也不新增原包不支持的 TWAIN 对比度能力；完整 SDK bitmap/ABI/CRT 与整个驱动仍未验收。**

**最新高 DPI 采集接线：** [11 档 DPI 协商、物理最高 1200 与三格式插值输出](../analysis/reimplementation/twain-high-dpi/REPORT.md)已接绑定前端。输出使用观测尺寸乘整数倍率，设备释放并关闭后复用原始缓冲做放大，不增加第四块分配；私有请求追加 output_dpi，公开 TWAIN 布局保持不变。高 DPI 单位溢出舍入、三传输像素与失败清理检查，Pi/源码构建结果见报告。**全幅高 DPI 受现有预算限制，完整能力/编辑/SDK、Windows/真实图像、UI/安装及整个驱动仍未验收。**

**最新三格式插值组件：** [Gray/BW 转换、固定黑白 mode1 抖动与 RGB/Gray/BW 放大](../analysis/reimplementation/twain-resample-color/REPORT.md)已加入独立 C API，原转换器、跨行状态和整图对照通过；Pi 当前源码加载与源码复建见报告。原 raw 算术接口保持不变，scan 接口执行 BGR 中间路径。**组件尚未接采集器，高 DPI/输出预算和请求接线、palette/缩小/其他编辑、原 ABI/Windows/UI/安装与整个驱动仍未完成。**

**最新 SDK 插值内核：** [字节样条与 RGB 图像放大](../analysis/reimplementation/twain-resample/REPORT.md)提供无分配/I/O 的独立行、纵向和整图 API，保留原边界、binary32 存储和非标准回代顺序，原代码数值对照通过。Pi 和 x86/x64 数值 DLL/源码复建见报告。**内核尚未进入采集前端；原 Gray/BW 转换、抖动、缩小、高 DPI 采集接线、完整 SDK/Windows/UI/安装与整个驱动继续开放。**

**最新参数协商修正：** [能力容器与 SET/RESET 顺序](../analysis/reimplementation/twain-cap-negotiation/REPORT.md)已进入共享核心，GETDEFAULT 保留当前索引，分辨率 RESET 各轴独立，尺寸按原时机缓存；TWAIN PixelType 不再自动改位深，XFERCOUNT 忽略无效值，QuerySupport 按原包失败返回。26 项本机、4,284 原代码操作对照及六 PE 源码复建通过，Pi 结果见报告。**当前仅支持能力子集，525 份描述经投影；palette/高 DPI 插值、不等轴采集、Windows/实扫、SDK/UI/安装与整个驱动仍未完成。**

**最新单位兼容修正：** [ONEVALUE UINT16、当前 GETDEFAULT 和进程文件名路由](../analysis/reimplementation/twain-units-compat/REPORT.md)已进入共享核心与两个 Windows 前端，修复此前单位阶段的类型/默认值差异，并支持物理尺寸 RESET。24 项本机与受限原始 CRT/选择器对照通过，六 PE 纯源码复建一致，Pi/隔离结果见报告。**尚无 Windows/真实扫描验收；其他能力协商、尺寸缓存、UI/SDK/安装与整个驱动仍开放。**

**最新扫描亮度功能：** [ICAP_BRIGHTNESS 与格式/传输分别处理](../analysis/reimplementation/twain-brightness/REPORT.md)已接设置、请求快照、采集和既有三种传输；Gray MEMORY、其余 Gray/RGB 和 BW 分别保留原算法。24 项本机/隔离检查、84 份新增图像解码及六 PE 源码复建通过，Pi 结果见报告。**尚无真实扫描或 Windows 执行验收，预览/完整编辑、能力其余语义、SDK/UI/安装与整个驱动继续开放。**

**最新默认黑白扫描功能：** [BW1 协商、Gray6 阈值转换与传输](../analysis/reimplementation/twain-bw/REPORT.md)已接当前前端；NATIVE 为 1 位 DIB、MEMORY 为对齐位流、FILE 仍按原路径扩成 BMP24。20 项本机/隔离检查及 264 份图像独立解码通过，六 PE 源码复建一致，Pi 合成结果见报告。**只有默认亮度已接；完整图像编辑、Windows/真实图像与整个驱动仍未验收。**

**最新 TWAIN 单位功能：** [ICAP_UNITS 与物理尺寸/区域换算](../analysis/reimplementation/twain-units/REPORT.md)已接共享核心，支持原六种单位协商并明确保留原包的区域映射异常。两种前端统一 RGB150/NATIVE0 默认；未绑定前端仍以 NODS 拒绝采集。13 项本机及源码隔离检查通过，六 PE 可独立复建一致，Pi 结果见报告。**尚无 Windows 执行、DSM/完整界面或真实扫描成图验收，完整驱动仍未完成。**

**最新打印 gamma 功能：** [独立 binary64 幂、gamma 表和现有渲染接线](../analysis/reimplementation/print-pow/REPORT.md)可用本方原生库生成不可变 Gray8 曲线后构建打印作业；当前 Pi 已实际加载本轮 `.so` 并通过 27 项绑定/渲染验证。8,120 组高精度对照、32 本机方法和四 PE 源码复建通过。**尚无新增物理打印或 Windows 执行；原 x87 ABI/FPU/CRT 与完整驱动未完成。**

**最新状态程序启动接线：** [固定同目录状态应用与监视器生命周期](../analysis/reimplementation/language-monitor-launch/REPORT.md)已覆盖参数、用户/会话选择、可选启动失败和忙关闭；212 本机、206 当前 Pi32 位模型通过，十个 PE 从纯源码独立复建一致。**尚无 Windows 运行验收，原控制总线/C++ ABI、完整界面/跨作业、SDK/安装与完整驱动仍未完成。**

**最新状态初始化接线：** [监视器身份帧与晚连接上下文](../analysis/reimplementation/language-monitor-context/REPORT.md)已把端口/打印机名送入现有解码器/控制器模型，含复制、job匹配清除、并发与停止处理。217本机/212当前Pi32位模型场景通过，八PE源码复建一致；私有IPC使用ABI2与新DLL文件名。**尚未执行Windows，自动启动器、原C++ ABI、真实spooler/UI/安装与完整目标仍未完成。**

**最新内核平台增量：** [EWS Windows 7/10 x86/x64构建](../analysis/reimplementation/ews-kernel-legacy/REPORT.md)已支持官方旧工具包/框架选择、x86调用约定和各目标INF；五个构建的SYS/INF从九项纯源码包复建一致。原Win10 x64默认产物不变。**仍未加载Windows或接真实USB，XP/Vista、完整内核与安装、SDK/UI/扫描及整个目标继续开放。**

**最新实机验证：** [原生Linux EWS固定GET](../analysis/reimplementation/status-ews-live/REPORT.md)已完成一次真实正常收发、已知release/close/dispose及原四个服务恢复；使用相同源码的专用ELF探针，共享库文件本身及原库ABI仍未验收。[Windows测试机与37项探针](../analysis/reimplementation/windows-lab/REPORT.md)已准备，当前安装恢复需确认，尚无已核验的Windows探针结果。**完整目标继续开放。**

**最新EWS内核候选：** [kernel/README.md](kernel/README.md)提供独立KMDF源码、Windows 10 x64构建器及草稿INF；编译/静态分析与PE结构核对通过。**没有Windows加载或USB执行，不能替代已验收内核。** 原绑定版本、兼容差异与剩余范围见[本轮报告](../analysis/reimplementation/ews-kernel/REPORT.md)；完整目标继续开放。

最新[Windows默认本地USB EWS通道](../analysis/reimplementation/status-ews-channel/REPORT.md)已接队列/设备树匹配、原互斥量及超时IOCTL，并进入状态服务默认查询/取消回调。无需加载原厂用户DLL或外部注入；**仍依赖兼容内核接口，独立内核/原库ABI、Windows/物理运行及完整驱动继续开放。**

最新[独立EWS协议与状态效果](../analysis/reimplementation/status-ews/REPORT.md)补固定耗材查询/取消报文、有界HTTP/XML、Linux EWS会话，以及显式通道绑定后的状态查询/取消；查询值进入CurrCart及五条历史。**仍未绑定默认Windows设备通道；Windows运行、物理取消、完整原库/安装及整个驱动继续开放。**

最新[状态控制器、设置和原生文本界面](../analysis/reimplementation/status-controller/REPORT.md)已接通知筛选、五记录耗材历史、按类型弹窗/EndDoc收尾及既有接收线程；新增`m1136-status.exe`、部分DLL和Windows隔离探针的两架构构建。**这是独立英文文本界面；原图文、本地化、全部动作、默认EWS效果、监视器启动器及Windows/完整驱动验收仍缺。**

最新[状态应用参数和接收生命周期](../analysis/reimplementation/status-runtime/REPORT.md)接通原key=value规则、显式原始/修正空格切分、帧深拷贝、界面租约队列和实际Win32接收线程；Stop与ready重置共用锁，未知完成继续保留。**窗口/对话框控制器、原C++ ABI、监视器启动和Windows运行仍缺，完整驱动未完成。**

最新[状态服务器消息与管道客户端](../analysis/reimplementation/status-message/REPORT.md)提供ZLMS收帧、printerid过滤、文档/状态/OEM/显示字段、请求头与独立重叠收发所有者。原版请求头未初始化的保留DWORD在新实现中置零。**尚未接状态窗口、原CLI/消息总线和启动器；Windows运行与完整驱动继续开放。**

最新[HTTP共享映射消费端](../analysis/reimplementation/language-monitor-shared/REPORT.md)已接ZlmsHttpServer、共享读写请求与结束清理，保留触发/实际字节区别；并修复队列关闭的停止信号丢失竞态。**映射生产应用、状态服务器、Windows实际运行、UI/SDK/安装及完整驱动仍开放。**

最新[PJLPass/AppRequest请求作业](../analysis/reimplementation/language-monitor-requests/REPORT.md)已按原前缀分派进入class-3，不再直接error50拒绝；跳过端口探测，保留PJL/EOJ、读写、计数和结束控制。**HTTP共享缓冲/状态服务器、Windows运行、UI/SDK/安装及完整驱动仍未完成。**

最新[作业计数所有权](../analysis/reimplementation/language-monitor-counting/REPORT.md)修复标准工厂TCP/class-3完成两次时的计数回绕；原内部逐次计数模式仍保留，工厂按每个接纳作业状态只扣一次。连续TCP及TCP到双向模型可正常关闭。**没有Windows或物理TCP验收，特殊路径/状态服务器/UI/SDK/安装及整个驱动仍未完成。**

最新[原监视器双入口及NT标准作业所有者](../analysis/reimplementation/language-monitor-factory/REPORT.md)已组合现有PJL、回复、队列、缓存和IPC，拥有模块/端口引用与关闭顺序。x86/x64部分DLL暴露原两个名称/序号及一个临时诊断入口。**Windows未运行，class-3计数回绕、HTTP/共享路径、状态服务器、UI/SDK/安装及完整驱动仍开放。**

最新进展：[本地IPC通知后端](../analysis/reimplementation/language-monitor-ipc/REPORT.md)已接PJL回复与系统完成回调，提供独立命名管道所有者及54项临时导出的两架构部分DLL。管道/线程模型检查与静态ABI证据见报告。**整套驱动仍未完成；没有Windows加载、原工厂/StartDoc及安装/完整实机验收，不能注册为完整替代品。**

最新[默认状态缓存与三格式后端](../analysis/reimplementation/language-monitor-cache/REPORT.md)实现UTEnc、原目录/命名、独立编解码、实际profile/文件API、暂存发布和旧数据备份；CacheWorkerInit提供报告存储，CacheReleaseWorker约束生命周期。60新场景、1,458向量、独立数学/线程检查及Pi模型和四PE源码复建通过。填充/越界/失败顺序差异已记录；Windows实际文件行为、原工厂/StartDoc、其他默认效果、IPC及完整安装/UI/SDK仍未完成。

最新[原生读线程与完成队列所有者](../analysis/reimplementation/language-monitor-workers/REPORT.md)使用实际Win32线程/事件/锁，接EndDoc控制快照、独立作业副本及已有系统完成策略；停止必须确认join，失败保留资源与步骤。44新场景+19复测通过优化、ASan/UBSan、ThreadSanitizer和Pi模型，340旧场景及四PE源码复建通过。Windows实际运行、原工厂/StartDoc计数、IPC/缓存和上层默认所有者仍缺，完整驱动未完成。

最新[PJL回复分派与可移植读循环](../analysis/reimplementation/language-monitor-replies/REPORT.md)新增机型查询、作业结束/取消、状态/纸盒/耗材/报告解析，保留原FF批次边界及丢尾行为。79新场景、261旧场景和独立数值对照本机/Pi通过，四PE源码复建一致。Windows原生线程、队列/IPC/缓存所有者、工厂/StartDoc与计数、Windows运行及完整安装仍缺，完整驱动未完成。

最新[监视器Win32系统策略](../analysis/reimplementation/language-monitor-system/REPORT.md)实现作业标志/队列查询、注册表写回、原子完成计数和系统命令，并生成原20字节通知帧。89新场景、172既有场景与两组各1,600向量本机/Pi通过，两架构部分DLL及四PE源码复建通过。实际读线程/回复解析、完成队列与IPC投递、原工厂/StartDoc和Windows运行仍缺，完整驱动未完成。

最新[上层EndDoc/EOJ核心](../analysis/reimplementation/language-monitor-end/REPORT.md)接通命名/通用作业结束、延迟完成、语言同步和设置收尾的注入服务流程。70新增场景、53流层与49基础回归及两组各1,600字节向量本机/Pi通过，四PE源码复建一致。原生读线程/队列/完成服务、工厂/StartDoc/状态解析/IPC及Windows运行和完整安装仍缺；完整驱动未完成。

最新[语言监视器上层读写和默认PJL启动](../analysis/reimplementation/language-monitor-stream/REPORT.md)已连接属性读取、时间和取消系统后端；53个新场景、49个基础回归、1,600组字节对照本机/Pi通过，x86/x64部分DLL与源码复建通过。原监视器工厂、StartDoc分类、状态/IPC/线程及上层EndDoc、Windows运行和安装仍缺，完整驱动未完成。

最新[语言监视器基础端口/作业层](../analysis/reimplementation/language-monitor-base/REPORT.md)提供C核心和NT/Unicode系统适配，处理13/14槽差异、作业句柄和下层I/O委托。49个场景本机/Pi通过，四个部分PE源码复建一致。暂不导出原监视器工厂，PJL/状态/线程和真实Windows运行仍缺，完整驱动未完成。

最新[滤镜默认Windows接线、RAW和原名导出](../analysis/reimplementation/image-filter-win32/REPORT.md)接通系统属性/流及既有处理核心，两架构部分DLL和ABI客户端已构建。50个新场景、61个既有COM场景及RAW头对照本机/Pi通过，源码包四PE复建一致。没有Windows执行或真实图像，完整驱动、SDK/UI/安装仍未完成。下方为此前阶段记录。

最新[滤镜COM/回调/缓存流](../analysis/reimplementation/image-filter-com/REPORT.md)实现类工厂和应用端接口，通过注入服务调用既有处理核心；优化/sanitizer与Pi各61个场景及集成测试通过，两架构COFF对象源码复建一致。默认Windows服务、RAW、原DLL导出和实际Windows执行仍缺，完整驱动未完成。下方为此前阶段记录。

最新[HPImgFlt处理核心](../analysis/reimplementation/image-filter-core/REPORT.md)新增原始系数/几何、GDI+调用及BMP24流输出，含x87/SSE舍入差异；本地完整映射输入和50个合成场景、Pi32位及四PE源码复建通过。当前是核心临时API，未接原滤镜COM/回调/缓存/RAW/预览，也未执行Windows或真实GDI+处理，整个驱动仍未完成。

最新[WIA采集参数兼容修正](../analysis/reimplementation/wia-processing-inputs/REPORT.md)按原包接受非零亮度/对比度，采集层不调整像素；类型检查和清理保留。本机八项、Pi96流场景/46解码及四PE源码复建通过。原M1130 INF注册的独立HPImgFlt尚未复刻，最终色调效果、Windows/实扫、SDK/UI及安装仍未验收。

最新[WIA与已有端口x64构建修复](../analysis/reimplementation/windows-unwind/REPORT.md)为三个模块及客户端显式生成栈展开信息；176条记录、110个代码目标静态核对通过，六个x86产物不变。源码包12个PE复建一致，八项合成回归通过。Windows运行、真实扫描、SDK/UI和安装仍待验收，完整驱动未完成。

最新[TWAIN x86/x64构建及ABI核对](../analysis/reimplementation/twain-x64/REPORT.md)已提供两种数据源和客户端的64位构建，并保留32位默认行为与当前产物字节；官方结构对照、x64栈展开记录、高位句柄合成检查及Pi32位回归通过，源码包六个PE可逐字节复建。Windows/DSM、真实图像、界面和安装仍未验收，完整驱动未完成。

最新 [`scanner_configure.py`](scanner_configure.py) 复用现有扫描状态机，在SET后执行启动前取消并释放；精确OUT守卫拒绝START。Pi真机GET/LOCK/SET/RELEASE全部应答，OUT/IN各228字节，14次原生调用正常，四服务恢复；本地普通/优化各323项、Pi36项及包内源码库复建一致。[源码包、真实记录与限制](../analysis/reimplementation/scan-config/REPORT.md)。未采集图像，完整Windows驱动、其他模式/恢复及SDK/UI/安装仍开放。

最新 [`native/wia_item_actions.c`](native/wia_item_actions.c) 与Windows adapter接通写属性前置入口和文件项删除/通知；COM覆盖标准Lock→Write→Acquire→Unlock，并修正服务接口引用为显式AddRef/Release。本机八项检查、25个动作场景与既有组、两架构各58项布局通过；当前源码Pi32位验证及包内源码四PE复建通过。[报告、源码包与原始返回规则](../analysis/reimplementation/wia-item-actions/REPORT.md)。没有Windows真实运行、真实文件删除或扫描证明，完整驱动仍未完成。

此前 [`native/scanner_capture_port_win32.c`](native/scanner_capture_port_win32.c) 实现借用已有Windows端口的独立采集与释放；新增 `sw_borrow`，传输声明支持x86/x64布局。优化/sanitizer和Pi各16+3组传输/31采集场景、本地14个旧TWAIN场景通过，四PE源码复建一致。[报告、源码包和句柄约束](../analysis/reimplementation/scan-port/REPORT.md)。仍须WIA参数/流/回调接线；没有Windows运行或真实图像，完整驱动未完成。

此前 [`native/wia_hardware.c`](native/wia_hardware.c) 和Win32适配已将STI Initialize接到设备端口、三事件、DeviceData配置及处置清理，ADF配置会控制条件Feeder树。优化/sanitizer、Pi32位各12组新场景和既有组通过，两个架构38项布局断言/四PE源码复建一致。[报告、源码包和实现差异](../analysis/reimplementation/wia-hardware/REPORT.md)。这是已写出的系统API接线；没有Windows运行或实扫，WIA采集/取消及完整驱动未完成。

最新 [`native/wia_init.c`](native/wia_init.c) 和Windows服务适配已接通 `drvInitItemProperties`，覆盖Root、Flatbed、Feeder、Film Frame、文件/文件夹和派生项的属性发布。优化/sanitizer、Pi32位各12组初始化及既有组通过，x86/x64两模块和两客户端可从源码包独立复建一致。[报告、源码包和行为差异](../analysis/reimplementation/wia-init/REPORT.md)。固定固件/状态/分辨率值是软件默认，不是硬件观测；没有Windows运行或实扫，完整驱动未完成。

此前[`native/wia_tree.c`](native/wia_tree.c)及[`native/wia_tree_win32.c`](native/wia_tree_win32.c)已接入基础Root/Flatbed/条件Feeder、WIA初始化/反初始化、同步重建/事件排队、STI锁转发和上下文释放。优化/sanitizer与Pi12组树/9字符串故障、既有各组通过，四PE可从源码包复建一致。[报告、源码包和限制](../analysis/reimplementation/wia-tree/REPORT.md)。属性/硬件初始化、采集和Windows实际服务验收仍缺，完整驱动继续开放。

最新[`native/wia_capabilities.c`](native/wia_capabilities.c)及[`native/wia_capabilities.rc`](native/wia_capabilities.rc)已接入COM能力枚举：三个通知事件、同步命令元数据、筛选、资源和缓存/释放有两架构原始依据。12组能力及25分配/25释放故障、本机优化/sanitizer和Pi既有组通过；英文资源表与原包字节一致，四PE可从源码包复建。[报告、源码包及限制](../analysis/reimplementation/wia-capabilities/REPORT.md)。命令执行/事件投递、设备树/硬件采集和Windows验收仍缺，完整驱动未完成。

最新[`native/wia_formats.c`](native/wia_formats.c)已接入COM格式枚举，支持属性校验中的同步回调；BMP/UNDEFINED/TYMED_FILE、原始零长度分配与故障行为有两种架构指令对照。优化/sanitizer和Pi各12组格式、12组COM/33路由/4,000次并发引用、既有12组180次属性请求通过，源码可复建四个PE。[源码包、报告与限制](../analysis/reimplementation/wia-formats/REPORT.md)。能力枚举、设备树/硬件采集和Windows验收仍缺，完整驱动继续开放。

此前[`native/wia_com.c`](native/wia_com.c)及[`native/wia_com_win32.c`](native/wia_com_win32.c)提供WIA2类工厂、IUnknown/IStiUSD/IWiaMiniDrv、聚合/引用及实际COM属性校验接线。优化/sanitizer与Pi各12组COM、33条方法路由、4,000次并发引用循环及既有12组/180次属性请求通过；x86/x64模块和客户端四PE源码独立复建一致。[报告、源码包与限制](../analysis/reimplementation/wia-com/REPORT.md)。硬件初始化、设备树/格式/采集、Windows运行和安装仍缺，完整驱动未完成。以下保留此前增量及其当时状态。

此前[`native/wia_properties.c`](native/wia_properties.c)和[`native/wia_services_win32.c`](native/wia_services_win32.c)实现WIA2属性校验及Windows服务接线，x86/x64部分模块与ABI客户端已构建。优化/sanitizer和Pi各12组/180次合成请求通过，源码包四PE可独立复建一致。[原始依据、源码包与限制](../analysis/reimplementation/wia-properties/REPORT.md)。这尚不是可安装的WIA COM驱动，设备树/采集/Windows运行仍缺，完整目标未完成。

最新[`native/twain_file.c`](native/twain_file.c)、[`native/twain_bmp.c`](native/twain_bmp.c)及Windows文件适配已接入绑定DS：NATIVE/FILE/MEMORY、16项能力、BMP24按行保存。原包SET创建/截断及GET内部临时路径/Format4异常行为有明确对照。本地15项、Pi15文件/14绑定场景和192例独立BMP解码通过，源码包三个PE可复建一致。[报告、源码包和限制](../analysis/reimplementation/twain-file/REPORT.md)。没有Windows运行或真实图像验收，完整驱动未完成。

最新[`native/twain_dib.c`](native/twain_dib.c)已接入TWAIN原生传输，绑定DS默认NATIVE0，保留MEMORY2选择；Gray8/RGB24转换、句柄所有权和分配失败重试已验证。本地12项检查、192例独立解码及Pi32位12个绑定场景通过，三个PE可从源码包独立复建。[报告、源码包和限制](../analysis/reimplementation/twain-native/REPORT.md)。没有Windows运行或真实图像验收，完整驱动未完成。

这里包含Python离线逻辑、原生C所有权/模拟适配及已在Pi完成固定作业真实USB正常返回的Linux PRINT后端，含明确标注来源/许可的JBIG公开算法移植；不是把原厂反编译C重新命名，也不是可直接替换Windows驱动的DLL。独立于HP运行时不等于clean-room或无第三方许可约束。

## 最新交付

新增[`native/twain_scan_settings.c`](native/twain_scan_settings.c)，修改共享核心及绑定采集器：75–1200dpi软件候选、Gray/RGB、inch区域和15项能力子集已传到扫描请求，默认RGB/150dpi。原坐标转换/RESET异常行为有明确对照；大页/高分辨率仍受预算限制。本地9项检查、Pi12组参数/12组核心/10个模拟绑定场景及12,917例数学对照通过。[本轮来源、版本差异和源码包](../analysis/reimplementation/twain-settings/REPORT.md)。没有Windows运行或真实图像验收，完整驱动仍未完成。

新增[`native/scanner_acquire.c`](native/scanner_acquire.c)、[`native/scanner_capture_win32.c`](native/scanner_capture_win32.c)和绑定TWAIN变体：GET/LOCK/SET/START/图像/RELEASE及Gray/BRG行重组进入原生C，Windows采集回调已接到USBSCAN库。新的DS只交叉编译，尚未实扫或Windows运行。本地12组核心/6个绑定场景分别通过优化和ASan/UBSan，另19例Python对照和Pi32位验证通过。[报告、源码包与行为限制](../analysis/reimplementation/scan-acquire/REPORT.md)。

新增[`native/scanner_usb_win32.c`](native/scanner_usb_win32.c)：原包使用的SetupAPI/USBSCAN通道已有独立发现、打开、重叠读写、超时和取消/完成实现，x86调用库已交叉编译。本地两种构建及Pi32位各16组合成API场景通过。[来源、源码包和限制](../analysis/reimplementation/scan-win32/REPORT.md)。它尚未接入扫描协议/TWAIN后端，也没有在Windows执行或启动扫描。

新增[`native/twain_core.c`](native/twain_core.c)和[`native/twain_win32.c`](native/twain_win32.c)：逻辑会话、10项能力子集、Gray8/RGB24快照的分块内存传输、取消与所有权处理已实现。两种本地构建及Pi32位各12组合成C场景通过；x86数据源和直接调用客户端已编译。[报告与源码测试包](../analysis/reimplementation/twain-core/REPORT.md)。当前Windows采集后端未绑定，尚未执行Windows程序或独立实扫，完整驱动仍未完成。

新增[`print_copies.py`](print_copies.py)、`prepare_job(..., copies=...)`及离线CLI `--copies`。默认1份字节保持不变；固定单页2份已在Pi一次发送2807字节，设备计数5761→5763，正常关闭和四服务恢复。[双份实机报告](../analysis/reimplementation/print-copies/REPORT.md)。本地78项相关回归通过，纸面仍待确认；CLI只导出文件，完整驱动未完成。

新增[`native/loader_core.c`](native/loader_core.c)及[`native/loader_win32.c`](native/loader_win32.c)，把装载/卸载模型推进到原生C和含三个原名/原序号入口的Windows x86 DLL。45项本地回归、Pi32位358个C合成场景通过；两次DLL构建及从源码ZIP独立重建的40个PE均字节一致。[报告和Windows合成测试包](../analysis/reimplementation/loader-native/REPORT.md)包含完整源码与运行说明，尚未执行Windows程序，1603项SDK算法与完整驱动仍未完成。

新增[`device_linux.py`](device_linux.py)、[`native/device_usb_linux.c`](native/device_usb_linux.c)及[`management_run.py`](management_run.py)：独立PRINT/EWS链路已在Pi完成电源、状态、页数及耗材五个固定查询，正常关闭并恢复四服务。当前采集到15/0、状态10407、页数5761和报告余量60%；已处理中文DISPLAY及通知/回复分包。[真实结果与限制](../analysis/reimplementation/management-usb/REPORT.md)。本地43项回归、Pi123个C替身场景及16项接线测试通过。完整驱动仍未完成。

新增[`scanner_capture_run.py`](scanner_capture_run.py)与[`scanner_capture_files.py`](scanner_capture_files.py)，接通实际CLI、私有原帧/PGM及取消/失败记录。[Pi入口准备](../analysis/reimplementation/scan-usb/capture-entry-prep/20261126-095913-20997b/REPORT.md)已通过24项合成测试和plan预览，尚未启动独立图像扫描。

新增[`loader_unload.py`](loader_unload.py)的`LibraryLifecycle`，补上x86来源的UnloadLibraries控制逻辑；37项相关测试通过。[来源与限制](../analysis/reimplementation/loader-unload/20261126-100230/REPORT.md)。本轮340项相关回归通过，Windows ABI/SDK算法及完整驱动仍未完成。

新增 [`scanner_linux.py`](scanner_linux.py)、[`native/scanner_usb_linux.c`](native/scanner_usb_linux.c) 和 [`scanner_capture.py`](scanner_capture.py)。独立SCAN GET6已在Pi读回100字节真实设置并正常恢复服务；Python原生接口和单页Gray8流程已接通并通过Pi模型测试，尚未启动独立图像扫描。[报告与实测范围](../analysis/reimplementation/scan-usb/REPORT.md)。

[固定独立页实机流程](../analysis/reimplementation/print-usb/first-page-execution/20261126-080024-822dac/REPORT.md)已通过主机侧发送与恢复：一次真实libusb bulk确认全部2807字节，native/root/issuer实际wait0，39帧原生日志一致，四个服务恢复。纸面待用户确认；独立扫描、Windows ABI/安装及完整矩阵仍未完成。以下为历史增量。

新增[`print_native_receipts.py`](print_native_receipts.py)：纯bytes的checked-core可观察顺序/计数、历史资源及部分stdout/退出收据核对，完整帧不被升级为checkpoint/close完成；35专项/隔离35及旧32/36/36/37/39/1147通过，[报告](../analysis/reimplementation/print-usb/native-receipts/20261114-193541-601714/REPORT.md)。6组旧Pi fake证据只作数据，9条故障trace为合成模型；无新C/ARM/USB，不替代旧固定fake精确成功核对，也不提供重试、授权、完整native语义证明或Linux启动。

此前新增[`print_sealed_preparation.py`](print_sealed_preparation.py)：先排他创建并同步永久`parent.once`意向，再调用既有非执行数据快照；同根不同编号/名称仍拒绝，不删除或释放。32专项/隔离32、双Python进程竞争及旧36/36/37/39/1147回归通过，[报告](../analysis/reimplementation/print-usb/sealed-preparation/20261114-182554-332616/REPORT.md)。只在Mac运行，无Pi/ARM/C构建或USB；占位格式不是旧父日志或最终收据，不提供真实授权、可信固定根、全局锁或Linux启动。

此前新增[`print_image_snapshot.py`](print_image_snapshot.py)：独占新目录/文件、受限写入、0400数据快照、同步/关闭写端关卡与既有只读绑定；未知失败保留，不rollback或重试。新36专项/隔离36及旧36/37/39/1147回归通过，[报告](../analysis/reimplementation/print-usb/image-snapshot/20261114-175237-851528/REPORT.md)。仅Mac验证，无ARM执行或Pi动作；快照不可执行，没有fd handoff/Linux launcher/批准来源，fsync返回不证明断电持久性。

此前新增[`print_image_binding.py`](print_image_binding.py)：私有目录锚点下的只读fake数据fd保留/名称身份与字节复核，一次取得、错误永久停止、已知关闭各一次及未知结果保留。新36专项/隔离36，旧ELF37/隔离37、39包和1147/隔离34通过，[报告](../analysis/reimplementation/print-usb/image-binding/20261114-171703-372326/REPORT.md)。仅在Mac运行；无执行/fd转移接口，不是可信根、Linux fd-exec或运行身份认证，无新Pi/C/USB操作。

此前新增[`print_linux_image.py`](print_linux_image.py)：bytes-only的限定ARM ELF加载信息检查、5个历史fake精确pin分类，无文件/启动/加载API，生产数据不能获得fake分类。37项专项/隔离优化模式37、包边界39及既有1147/隔离34通过，[报告](../analysis/reimplementation/print-usb/linux-image/20261114-074322-736491/REPORT.md)。没有新Pi/ARM执行或C构建；结果不授予执行，不证明真实loader/依赖/运行映像，Linux生产父启动链仍未实现。

此前[当前v2 Pi构建/fake验证](../analysis/reimplementation/print-usb/pi-v2-build/20261114-052202-412301/REPORT.md)已在用户新批准后通过：ARMv6/32位、GCC12.2与`-Werror`，170个审计/309个journal-plan例及6组故障样例成功；5个审核后的fake共调用17次。真实libusb链接程序只编译/静态检查、未执行，生产阻断不变。服务状态/PID与依赖摘要前后一致，无服务修改、打印或私人文档；300项取回证据核验。没有Pi整套Python、sanitizer或Mac父控制器运行，Linux生产启动链/真实授权及维护门槛仍缺。

此前[v2 Pi build-only/fake包](../analysis/reimplementation/print-usb/pi-v2-prep/20261114-033058-416422/REPORT.md)已完成本机准备：39项包测试，包内源码新5个Mac普通fake的170个审计/309个journal-plan例及6组故障样例通过；全套1147、隔离34回归通过。既有native源码、v1工具不改，无新sanitizer构建。93,593字节源代码包没有二进制、Mac父控制器或用户文档；尚未上传/联系Pi，生产程序本轮不编译、不运行。新版Pi构建/fake需另行授权。

此前[`print_parent_rehearsal.py`](print_parent_rehearsal.py) 与 [`print_parent_receipts.py`](print_parent_receipts.py) 新增仅fake父控制器、启动前永久封存及收据交叉检查；子进程启动前完成file/directory fsync，核验私有执行快照，日志失败仍等待已知子进程。同根不同ID及跨父进程不能再次启动，成功也不自动解锁。**1147项全套、34项聚焦/34项隔离通过**；复用已审计ASan+UBSan fake C，无新C编译，见[报告](../analysis/reimplementation/print-usb/parent-rehearsal/20261114-025433-299540/REPORT.md)。包装器 `tools/print_parent_rehearsal.py` 只支持四个固定fake摘要及显式离线策略；不是实际授权、运行映像认证或Linux生产launcher，没有Pi/设备/服务/用户文档操作。

此前原生 [`print_usb_journal.h/.c`](native/print_usb_journal.h) 与 [`print_usb_transaction_main.c`](native/print_usb_transaction_main.c) 已接通实际持久sink及checked核心，Python [`print_native_plan.py`](print_native_plan.py)提供规范计划与保守读回。计划绑定字节/目标/预算及注册根，先排他占位/fsync才进入后端。**1113项全套、29项隔离/新C sanitizer组合通过**，详见[报告](../analysis/reimplementation/print-usb/native-journal/20261114-011735-748736/REPORT.md)。生产激活明确拒绝`production_policy_not_enabled`；真实批准、构建/runtime身份、跨ID未知结果冻结及维护策略未完成，新版未Pi构建。本轮未触及设备/服务/用户文档。

此前原生 [`pu_send_checked()`](native/print_usb_linux.h) 已实现实际C缓冲区SHA256核验和同步调用意图/回执钩子；170个新C场景普通/ASan+UBSan、全套1084项与隔离8项通过，见[报告](../analysis/reimplementation/print-usb/native-audit/20261113-204103-336848/REPORT.md)。生产持久sink/manifest授权/CLI未接线，生产Linux旧`pu_send()`入口已拒绝`audit_required`。新版C只在本机fake环境测试，未Pi构建，不能沿用旧包的实机授权。

此前[`print_transaction.py`](print_transaction.py) 新增外部manifest/job摘要与不可变字节绑定、私有单次占位、持久意图/回执和保守读回。48项隔离测试、全套1076项通过，完整/缺失回执合成样例保留；见[报告](../analysis/reimplementation/print-usb/transaction-core/20261113-193357-675256/REPORT.md)。只读固定manifest/job叶子，不读取原图；只支持offline日志模型，无launcher/USB/服务入口。**尚未接入原生CLI**，生产摘要核验及日志门槛不能据此关闭。

此前[Pi ARMv6构建/fake子阶段](../analysis/reimplementation/print-usb/pi-build/20261113-053622-014930/REPORT.md)已在第二次单独授权后通过：GCC12.2保持`-Werror`，64个fake C场景、56,455字节内存比较和3项fake CLI检查成功。`native/print_usb_linux.c`及独立CLI已在Pi编译/链接系统libusb，并核验ELF/导入符号，但真实产物未执行、未访问USB。首次32位比较失败和本地修复证据保留；此前Mac的1028项回归、12项隔离及普通/ASan+UBSan结果不冒充Pi全套测试。核心仍限定PRINT OUT01，短写/错误不重试；服务未改，无独立出纸证明。

后续完成[对应6.12.109发行源码生命周期审查](../analysis/reimplementation/print-usb/kernel-review/20261113-184811/REPORT.md)：正常内核alt0释放跳过SET_INTERFACE和toggle重置，但仍清理URB；open/close涉及整机PM。本轮只审查公共源码和本地材料，未改后端、未SSH或运行USB。[生产日志/维护窗口契约](../analysis/reimplementation/print-usb/PRODUCTION-GATES.md)已有离线基础及原生持久sink/受阻断CLI；生产批准/身份/全局协调和现场保护尚未完成。

这是明确受限的同步首版：timeout不是硬截止，停止只在调用之间生效；运行时副作用、生产事务日志、服务仲裁和实机接受仍待验收。生产构建器`tools/build_print_usb.sh`仅允许Linux/libusb1.0.26，只构建不执行；现场操作另按[打印验证计划](../analysis/reimplementation/print-usb/PRINT-VALIDATION-PLAN.md)授权。仅无设备测试可用：

```sh
.venv/bin/python -B tools/validate_print_pi_v2_bundle.py
```

旧 `validate_print_usb.py` / `validate_print_transaction.py` / `validate_print_native_audit.py` / `validate_print_native_journal.py` 保留各自源码pin、固定计数和证据规则；上述新入口增加包检查，并调用不改动的 `validate_print_parent_rehearsal.py` 做1147项回归，在新目录保留结果，不覆盖历史validation。

已有 1 位黑白图时，可用 `print_pbm.page_from_pbm(p4_bytes, mono_page, stripe_height=128, codec='two-line-tp')`，把结果作为单元素 tuple 交给 `print_job.build_job(..., max_job_bytes=...)`。该库入口要求 raw P4 尺寸精确匹配显式画布；不会自动选纸、抖动、生成提交许可或连接设备。[实尺寸与参考作业对照](../analysis/reimplementation/print-usb/postboot-port/20261123-115249/REPORT.md)。原有导出 CLI 仍只接受 P5。

此前[PGM文件输入阶段](../analysis/reimplementation/print-input/REPORT.md)：**1016项（978+38）通过**，新增38项隔离通过，37项无原生依赖。严格PGM→渲染→JBIG→完整作业已有可运行CLI，输出原PGM、二值PBM、作业与哈希清单；只写本地新目录，不访问设备。此前[MX=16即时ATMOVE](../analysis/reimplementation/print-atmove/REPORT.md)已接入，旧文中的固定模板限制仅适用于原有两种codec。Windows策略等价、真实libusb/内核运行和独立Pi出纸仍未验证。

```sh
.venv/bin/python -m driver_reimplementation.print_export --help
.venv/bin/python tools/validate_print_input.py
```

## 运行

在研究根目录执行：

```sh
python3 -m driver_reimplementation
python3 -m driver_reimplementation.scanner_demo
python3 -m driver_reimplementation.scanner_rows_demo
python3 -m driver_reimplementation.scanner_session_demo
python3 -m driver_reimplementation.scanner_transport_demo
python3 -m driver_reimplementation.scanner_bridge_demo
python3 -m driver_reimplementation.scanner_completion_demo
python3 -m unittest -v test_driver_loader.py test_driver_wdf.py test_scanner_settings.py test_scanner_wire.py test_scanner_rows.py test_scanner_session.py test_scanner_transport.py test_scanner_bridge.py test_scanner_completion.py
```

上述Python代码只依赖标准库和本目录的数据文件；新增原生C原型需另行编译，不由这些演示自动加载。演示使用模拟接口或合成字节，不读取原厂DLL，不进行USB/网络I/O，不创建`.sys`文件或扫描图像。Mac开发核验工具需要venv中的pefile、Capstone及clang；运行核心不需要它们。此前灰度阶段验证为`.venv/bin/python tools/validate_print_render.py`：Python961项通过，新增23项隔离通过（20项无原生依赖）；328组渲染对照及整页Gray8→JBIG→作业取图回解通过。新C模型普通/ASan+UBSan覆盖16组几何/量化，不是厂商渲染器，不覆盖Python或设备。此前作业阶段938项通过，新增25项；283组TP及51份完整作业对照通过。此前JBIG阶段913项通过，新增18项；332组有效图像、T.82固定向量及全页尺寸位图通过。上一打印封装阶段895项通过，公开HPLIP函数909组字节对照通过、当时无新sanitizer构建。此前进程中断边界阶段867项通过，新增8项、39项进程测试隔离通过。上一进程接线阶段859项通过，新增31项。上一映射阶段828项，8个集成方法组织24个原生场景，普通/ASan+UBSan分别24/23场景通过；故意只读页故障只在普通构建执行，不证明跨进程无竞争。上一读取协调阶段为820项与固定宽度ioctl探针。上一私有文件阶段为776项。须保留原生产物与引用资料；测试不链接/执行真实libusb。上一usbmon阶段为719项，Mac64位布局探针不是Pi32位运行证明。旧阶段验证器有固定报告路径，复现时应使用副本/快照，避免改写已入链的历史JSON。此前各阶段报告保留不变，上一桥接阶段仅修补scanner_usb_sim.py两处已关闭对象的保留表移除，保存基线与哈希；最新读取协调阶段对scanner_capture_store.py的checkpoint增加两次命名目录同步，保存旧版并逐字核对唯一替换，API未改；最新中断边界阶段对scanner_process_provider.py作单独、有基线及哈希的修正；其他旧运行核心本轮未改。历史阶段的公开API修订已保存旧版/哈希，不能将更早的旧哈希约束直接套用当前工作树。

## 已实现的部分

### `native/print_usb_linux.h/.c` / `native/print_usb_main.c`

新增C打印后端不是扫描模拟provider的别名：使用标准libusb头文件和真实API符号，独立进程默认不接触设备，执行须显式身份/预算和三道防误操作参数。私有context/handle、PRINT接口0的claim/release、序列号/当前配置/alt检查与OUT01分块已写出，生产Linux链接及设备调用未执行；测试符号和构建宏不进入生产构建器。

主机确认计数、未知count、错误、迟到成功与claim/release/close事实分开保存。最多16MiB/256次bulk，短写不续写、未知不当零，不做ZLP/reset/clear-halt/detach。同步库内部可能在超时后继续等待，因此不是硬截止或生产取消机制；stdout JSON也不是抗崩溃事务日志。release可能影响设备，未审查实际Pi内核前不能宣称无副作用。详见[后端报告](../analysis/reimplementation/print-usb/REPORT.md)。

### `print_input.py` / `print_export.py`

`parse_pgm()`严格解析P5/255单幅Gray8，保留原始文件/头部/像素；拒绝截断、尾部、多图、其他maxval及16位输入。maxval后只消费一个空白字节，不strip像素或猜测CRLF。`prepare_job()`接通1…32页，显式共享画布、参数、RenderPlan、codec和条带；所有源图必须完整放入画布，没有缩放或隐式裁剪。

CLI只读可信本地普通文件；新建0700输出目录、0600文件，保存原PGM、渲染PBM、完整PJL/ZJS与manifest。拒绝已有目录/符号链接/FIFO；本地短写、零进展、回读哈希、同步失败和中断均有测试。失败保留现场且不提交打印；目录同步失败时即便manifest存在也不返回成功。不是恶意同UID路径变化防护、原子源快照或断电耐久保证。

输入预算64MiB像素/文件头64KiB，常规作业累计源64MiB，最多32页。`--copies 2` 默认设置每页设备份数为2。与 `--collate` 合用时，按完整的输入页序生成两套记录，每页设备份数为1。清单分别记录输入页数、整套份数和展开后的 ZJS 页数。常规作业累计上限为64Mi像素/8MiB二值图，逐份整理作业累计上限为128Mi像素/16MiB二值图及128MiB源像素。输出上限均为16MiB。源、渲染与作业多份保留，不宣称RSS硬上限。详见[输入阶段报告及CLI示例](../analysis/reimplementation/print-input/REPORT.md)和[逐份整理验证](../analysis/reimplementation/print-collate-export/REPORT.md)。

### `print_jbig_at.py`

两行TP、MX=16即时自适应模板移动，GPL-2.0-or-later公开算法适配；`two-line-at16`为第三个显式codec。109组图像和3份混合codec完整作业对照、不同TX真实移动见证及整页回解通过，阶段总978项（新增17项）。参考程序y-2越界采用明确两处边界修正，原始源码/失败产物保留；不是无修改的上游对照或Windows启发式/延迟策略等价。无真实设备证明，详见[ATMOVE报告](../analysis/reimplementation/print-atmove/REPORT.md)。

### `print_render.py`

`GrayRaster`显式指定Gray8尺寸、stride、存储行序及精确不可变源字节；`RenderPlan`指定源x镜像、顺时针90度整数倍旋转、目标位置、阈值/Bayer4模式和相位。`render()`返回保留原源对象/全部padding的结果及可接入既有作业的`RasterPage`。完整源必须放入显式画布，不能裁剪/自动fit；仅未覆盖画布和DWORD对齐区为明确白区。阈值/Bayer4是有意有损转换，0黑/255白→1标记/0白；不是HP FED、gamma/色彩管理或设备墨点极性的证明。

23项新增测试与328组不同遍历方式的C模型对照通过，完整合成Gray8页已压缩/组装/回解；原灰度与二值图分开保存。最大64MiB源数据，输出仍受8MiB/64Mi像素预算；无RGB、PDF、字体、图像容器解析、缩放或设备I/O。详见[渲染阶段报告](../analysis/reimplementation/print-render/REPORT.md)。

### `print_job.py` / `print_jbig_tpb.py`

新增固定两行模板＋典型行预测，保留跨条带LTP/概率/前行上下文。order=3/options=0x5c与Windows SD构造字段相符；L0仍显式提供。派生ZjbigEncoder把基类MX=0改为16；本节`two-line-tp`仍为固定模板MX=0，不含ATMOVE。新`two-line-at16`已在独立模块实现即时ATMOVE，但仍不能冒充原厂选择策略或最终设备设置。模板/TP逻辑参考移植JBIG-KIT并适用GPL-2.0-or-later，无ATMOVE/差分层/SDRST，旧三行codec未改。

`RasterPage(settings, bitmap, stripe_height, codec)`与`build_job(pages, *, max_job_bytes)`接通紧凑完整栅格→有效JBIG→单色单面、多页PJL/ZJS。现支持三种明确codec、1…32页、总64Mi像素/8MiB源数据及不超过16MiB作业；每页设备份数1，不接受任意PJL文本或不透明预压缩体。前缀按公开HPLIP路径包含PCL Reset/UEL/ENTER LANGUAGE，结束用ZJS END_DOC，不猜加EOJ/UEL；不发送任何命令。283组TP与51份完整作业对照通过，不代表设备接受、Windows ABI、完整渲染或实际参数语义。见[作业阶段报告](../analysis/reimplementation/print-job/REPORT.md)。

### `print_jbig.py` / `print_jbig_tables.py`

纯Python受限T.82压缩：单平面/单层、固定三行模板、显式条带、无TP/DP/AT移动，BIH的MX/MY/order/options为0。紧凑MSB-first 1bpp输入，严格长度/无效尾位检查；64Mi像素/8MiB输入上限及显式不超过16MiB的输出预算，不把缺失像素补白。`encode()`返回完整JBIG，`encode_mono_fragment()`接回既有ZJS；运行不调用公开C参考程序或原厂插件。

QM/模板逻辑与表参考移植Markus Kuhn的JBIG-KIT 2.2，**GPL-2.0-or-later**，完整文本在[licenses/JBIG-GPL-2.0.txt](licenses/JBIG-GPL-2.0.txt)。非clean-room；未来组合发行需核对许可证/对应源码义务。18项新增测试、332组有效图像对照及4992×7016合成栅格完整回解已通过；Mac编码约6.1秒不是Pi性能。已有显式Gray8阈值/Bayer4和限定完整PJL；原厂半色调、最终BIH/自适应选择策略/极性/可打印区及独立实机验收仍未完成（即时ATMOVE已由第三codec另行实现）。详见[JBIG阶段报告](../analysis/reimplementation/jbig-core/REPORT.md)。

### `print_zjs.py`

独立离线ZJS数值格式：大端JZJZ、16字节块头、12字节UINT32参数、限定0至6块类型；严格数量/长度/预算检查。单色页参数明确提供，32位宽度对齐。已有20字节BIH与不透明压缩体按65536字节HID块封装，保留16字节尾部对齐及恰整块时的空尾块；不删除真正体尾零。另有显式0/1样本的MSB-first位打包，不填补缺行/缺像素。

封装阶段28项新增、当时全套895项通过；公开HPLIP函数在内存环境实际执行，909组输出字节一致。**此模块本身不是JBIG压缩器或完整打印后端**：该阶段无灰度半色调、完整PJL/Windows作业语义、设备访问或有效JBIG图像验证；其测试体仍是不透明合成数据。新的有效压缩由上述`print_jbig.py`提供。单流/位打包样本16MiB上限不是完整A4生产性能证明。详见[打印主路径报告](../analysis/reimplementation/print-wire/REPORT.md)。

### `scanner_process_worker.py` / `scanner_process_provider.py`

独立exec的合成worker唯一持有匿名源映射，父进程只接收有界管道字节副本，现已接回原InjectedReader/选择器/私有日志。来源仍为固定合成身份；没有Linux设备/sysfs/ioctl入口。worker拒绝foreign负载请求，IPC序号/op/长度严格匹配；超时/坏帧/未知写入不重放，迟到回复只保留诊断。

代理接收调用者预启动的可信、独占Popen，**不是安全生产launcher**。不用Popen.poll或输出EOF冒充自己的waitpid回执；显式EOF请求、精确退出回执和一次性管道关闭分离，未知结果保留。原请求与测试gate控制分别计数。31项新增，全套859项通过，详见[进程接线及内核生命周期报告](../analysis/reimplementation/process-provider/REPORT.md)。最新[中断窗口修正](../analysis/reimplementation/process-boundary/REPORT.md)新增8项、全套867项通过：消耗性read/缓存追加被中断时永久保留未知，不再次读取或dispose；close的未知标志先于尝试标记，不能误报未执行的关闭；select返回后重新检查期限。首轮5个断言失败及旧版完整保留。Popen部分启动尚不在覆盖内。

Linux VMA引用及延迟fput使“helper退出=内核reader已注销”不成立；父进程不持有源映射是结构边界，不是捕获完整性证明。

### `native/scanner_mapped_owner.h/.c`

在独立C可执行程序中真实运行匿名共享映射、合成writer子进程、父映射只读保护、本地socketpair、票据和waitpid。ACK不是退出，退出请求不是退出回执；匹配owned PID已reap且借用全部归还后才unmap/close。进程内票据不复用，单活动owner避免另一个worker继承未跟踪资源；未知close/ECHILD不盲目回收。

24个原生场景、8个Python集成方法；详见[映射生命周期报告](../analysis/reimplementation/mapped-owner/REPORT.md)。尚未接入InjectedReader，不是Linux provider，不证明内核usbmon/USB工作结束。必须使用专用单应用线程程序，不能直接在任意CPython中经ctypes fork，不允许signal handler重入或未知额外使用者。

### `scanner_usbmon_ioctl.py` / `scanner_usbmon_reader.py`

明确caller32/64、字节序及generic ioctl配置的codec，不推断实际Pi ABI。注入式MFETCH固定nflush=0，先核对头/offset范围和连续性，再只读目标负载；写盘及目录checkpoint后才可显式MFLUSH。flush返回是移除数量，零/短/未知不当成功，绝不重试。迟到的移除或文件封存事实不会恢复逻辑成功。

没有真实ioctl/mmap/provider，没有打开设备。借用provider的独占/pin/生命周期须另行实现；头部重读不是排他证明，GETX容量0也不是peek。44项测试、完整820项通过；[读取协调层报告](../analysis/reimplementation/usbmon-reader/REPORT.md)保留3项失败反例、旧writer基线和架构验证限制。

### `scanner_capture_store.py` / `scanner_capture_boundary.py` / `scanner_capture_pipeline.py`

真实普通文件路径：0700目录/0600日志，先筛选目标才写入，链式帧与结束标记、fsync和回读哈希分别留事实；短写、ENOSPC注入、中断、子进程SIGKILL均有测试。未知open/close不猜结果或重试关闭，需进程范围清理；无finalizer。文件一致不等于捕获完整或断电耐久。

采集路径仍为不可变ring、显式offset和调用者所给身份观察的模型；全范围检查后才复制目标负载，检查后/写盘后/封存前重新核对精确Witness。失败保留pending批次，本地确认不等于MFLUSH。没有真正ioctl/mmap/netlink接收器，不读sysfs或设备。新Linux源码核验指出端口0不是认证，也不能虚构SO_RXQ_OVFL零计数。

57项新增隔离测试通过，报告及限制见[私有写盘/采集边界报告](../analysis/reimplementation/capture-io/REPORT.md)。演示只写合成数据到本机临时目录：

```sh
.venv/bin/python -m driver_reimplementation.scanner_capture_demo
```

### `scanner_usbmon.py` / `scanner_usbmon_demo.py`

只处理调用者提供的、明确ABI的64字节usbmon头与负载；**无真实捕获、/dev/sysfs、ioctl/mmap、文件写入或设备操作**。先select目标bus/address，后commit负载，非目标及@填充的负载不访问/保存。epoch/generation/配置/描述符/端点身份均显式；这是调用者断言，尚非现场身份监测。

保留原始头/负载，截断不补齐，重复/缺失URB与同端点并发不猜配对/字节顺序，错误/短OUT不拼成成功流。`scan_chunks()`不是libusb传输或ASP帧。固定Linux v6.1源码发现提交错误丢失不计入dropped的路径，因此始终不宣称capture_complete。

该阶段新增56项、总数719项通过；首轮4个断言失败及修正基线保留。后续私有写盘已接通如上，仍需实际读取、现场身份观察和终止边界。Mac C布局探针不等于Pi32位运行验证。详见[离线usbmon报告](../analysis/reimplementation/usbmon-offline/REPORT.md)。合成演示：

```sh
.venv/bin/python -m driver_reimplementation.scanner_usbmon_demo
```

### `scanner_usb_backend.py` / `scanner_usb_bridge_demo.py`

新`AsyncSimulationBackend`通过精确CallTicket接入旧`BoundedChannel(recovery=True)`/`ScanBridge`，公开组合NativeTransfer和PacketReservoir，而非嵌套PacketLink的独立账本。**仍是合成USB provider，本地claim不代表真实设备资源。**

- 合成单页控制序列`[0,7,2,1]`，SET分头/body，`abcXdefY`还原两行`abc/def`且保留源/padding；协议CANCEL不调用host cancel。
- 512字节物理接收与32字节逻辑头严格分开；buffer来源关联原native证据，保留spill但不误归下一条命令。
- 迟到/错误完成只保留事实，未知count不变成0；cancel不是完成。明确dispose不pump/cancel、不修复通道UNKNOWN；bind入口前中断不能伪造票据关系。
- 每backend4096条记录+一份拒绝、4MiB保守预留；最多8次reap/一次cancel，恢复期限不延长。预算不是RSS上限，也未验证真实A4吞吐。
- 该阶段47项新增、阶段总数663，现纳入961项；包含真实SIGINT、native及Python保留表中断。旧C套件在三种构建重跑；未对全CPython/FFI作sanitizer验证。

详见[异步通道/桥接报告](../analysis/reimplementation/usb-bridge/REPORT.md)。显式演示：

```sh
.venv/bin/python -m driver_reimplementation.scanner_usb_bridge_demo --library analysis/reimplementation/usb-bridge/runs/20261107-072213-781522/libsim-normal.dylib
```

### `native/scanner_usb_sim_abi.c` / `scanner_usb_sim.py`

固定宽度C ABI与ctypes把下述异步核心接到Python包暂存层，原生C回调不调用Python。**仍是无设备模拟器，不是live USB backend**；上节现已补上现有ScanBridge的票据接线。

- C保留注册表使用单调ID和不复用的TLS控制者生成号；Python保留表按Thread对象身份检查。库有意pin到进程结束，不依赖finalizer。
- 先复制不可变状态/诊断，再close/forget；原生调用返回前后中断都不重发原传输。实际SIGINT仅发给测试子进程。
- 每流16份记录/1MiB诊断预留，操作最多8次观察；显式收尾最多8次reap、一次cancel，共享不可延长期限。取消不释放测试门，失败流不恢复。
- 事件报错但仍pending也立即停止正常poll，迟到native完成仍只成为证据；原始count未知不变成确认零字节。
- 该阶段新增37项Python测试、阶段总数616；现纳入961项。10个C ABI场景通过普通/ASan+UBSan/TSan。CPython全进程及真实libusb未被sanitizer验证。

详见[异步模拟接线报告](../analysis/reimplementation/usb-sim-adapter/REPORT.md)。直接操作NativeTransfer只有单次预算；真实父资源树及claim/close不确定状态回传仍缺失。当前NativeTransfer/PacketLink关闭后可显式完成中断的保留表移除，旧版快照及精确两处修订已记录，不增加native调用。

### `native/scanner_usb_async.c` / `scanner_usb_packets.py`

新增libusb 1.0.26契约原型：按真实公开头文件编译C核心，运行时注入自写submit/cancel/events替身；Python包暂存层有29项新测试。**两者现经上述模拟ABI/ctypes接通，仍不是live USB backend**。

- 匹配完成回调之后，还须等独占events调用退出，才允许复制/释放；取消接受、NOT_FOUND和worker join均不替代完成。
- IN容量按显式端点最大包取整，32字节逻辑头可使用512字节物理接收，合法余量保留；OUT不补齐、不附加ZLP、不重放短写。
- OVERFLOW即使count在范围内也不导出可信像素；只保留明确标注的初始化缓冲诊断，不能补白或修复图像。
- 有pending/spill时`before_write`拒绝后续OUT，避免已缓冲ACK误归新命令；也会保守拒绝一些有缓冲事件的CANCEL，不是完整生产取消策略。
- Darwin取消可能执行ClearFeature(ENDPOINT_HALT)，当前拒绝该配置。Linux契约声明不是OS检测、硬件授权或全局独占。
- 新20个C场景与旧15个ABI/22个owner场景均通过普通/ASan+UBSan/TSan；该阶段整套Python579项通过，现已纳入961项回归。异常自动释放标志的回调后禁止再调用cancel/pump，该故障样例保留未知slot/buffer到测试进程退出，不宣称全部分配归零。实际libusb库、内核和CPython全进程未被这些sanitizer验证。

底层C接口借用context/device；新模拟ABI已提供固定宽度FFI、注册表和库pin，但未实现真实claim/close恢复。不要直接交给ctypes猜底层结构。详见[USB契约报告](../analysis/reimplementation/usb-contract/REPORT.md)及[未执行的捕获计划](../analysis/reimplementation/usb-contract/CAPTURE-PLAN.md)。

### `scanner_native_memory.py` / `native/scanner_memory_abi.c`

已将Python传输/桥接接到自有C内存provider，要求`recovery=True`及明确加载可信的本地库。**没有USB实现**，工作线程只处理合成字节，不回调Python。

- 固定宽度C ABI与本地生成号，避免ctypes猜测pthread/owner结构布局；原生数据在join后复制，随后才retire。
- 绑定/提交/复制/释放前后的中断保留调用身份与结果，C已完成而Python未收到返回值时不重发原操作。
- 实际SIGINT、GC保留、错误/迟到报告及原生短读写均有验证。主机取消和协议CANCEL分开，失败会话不恢复。
- C注册表和Python保留表维护未收尾对象；动态库有意保持进程生命周期引用，不声称卸载或全进程内存归零。
- 该阶段39项新Python测试、当时全套550项通过；15个C ABI场景在普通/ASan+UBSan/TSan通过。检查器未覆盖整个CPython/ctypes进程。

运行新演示需`python3 -m driver_reimplementation.scanner_native_demo --library <可信自编译库路径>`；验证器给出路径。详见[跨语言报告](../analysis/reimplementation/native-adapter/REPORT.md)。

### `native/scanner_owner.c` / `.h`

独立C11/POSIX资源所有权原型，现由上述内存ABI接到Python，**仍未实现USB**。测试实际运行malloc、pthread工作线程、TLS析构和join；设备/context/interface仍为模拟堆对象。

- 层级资源有独立ID、持有/不存在/未知事实；部分初始化失败不丢掉已分配资源，未知子资源阻止父资源释放。
- 工作函数返回不代表线程及TLS析构结束；独立joiner实际join后才允许销毁缓冲区，回执自身也以引用计数保留。
- 合作式主机取消不强杀线程；超时保持隔离。原生写入副本、部分读取和无效count分别核验，不把错误当成功。
- 工作函数不得留下比worker更长寿的异步使用者；本轮不证明真实USB完成安全。单次有界观察也不是整体恢复预算。
- 22个原生场景分别在普通/ASan+UBSan/TSan构建通过，每轮含200次串行传输；仅Mac arm64，未测Pi/Windows。

详见[原生接口说明](native/README.md)、[验证报告](../analysis/reimplementation/native-owner/REPORT.md)。

### `scanner_completion.py` / `scanner_completion_simulation.py`

可选主机传输完成确认，通道/桥接需显式`recovery=True`，默认不开启。当前仅有内存后端，尚非原生内存安全实现。

- 每次底层read/write绑定唯一对象身份`CallTicket`，拒绝跨通道/复制/旧完成票据。
- 后端提供`bind_call/reap_call/cancel_call`。主机取消请求最多一次；接受不等于完成，不是扫描协议CANCEL或USB reset。
- `reap_pending(ticket, deadline)`每次只观察同一调用，默认最多8次，取消和收割共用不能延长的期限；不重新提交读写。
- 合法且已settled的最终回报必须符合类型、请求上限及前缀/计数单调规则，才允许解除在途隔离并另行close；默认路径和失败扫描均不恢复。
- 回报中的读字节/写计数是单次底层调用的累计结果，不是增量或完整扫描命令；晚到字节保留但不自动重放到失败会话。
- provider必须真正保证工作者/回调不再访问内存；Python票据不能代替真实完成屏障。异常claim/close、完整资源树和原生后端仍未实现。

详见 [完成确认与受限收尾报告](../analysis/reimplementation/scan-completion/REPORT.md)。

### `scanner_bridge.py`

受限的单线程、调用者驱动桥接，拥有一个事务模型及抽象通道；只使用它们的公开接口。

- `begin()`先建立总预算，再claim，不自动发送LOCK。
- `send(intent, header)`在任何I/O前核对当前待发意图的对象身份及显式主头，拒绝外来/复制/过期/重复意图；每次只提交一个命令。
- `poll()`只读一帧，未发出当前意图时禁止读取；命令/idle/总期限取最早者，不由调用者另猜期限。
- 完整但迟到/带错ACK仅更新资源事实并停止，不推进事务或交付图像；写入故障先按回执记账，未知完成不冒充未发送。
- cancel可安全撤回桥接确认尚未提交的LOCK/SET/START；已提交控制交换等待ACK，残留/排空帧仍由调用者持有。
- 内容/协议错误只允许明确请求可信清理，传输硬故障禁止继续使用；独立本地close不能代替设备RELEASE。
- 重入变更被拒绝；用户中断在保守记账后继续传播。没有后台线程、全服务锁、自动run循环或真实USB后端，不能抢占阻塞回调。

详见 [桥接报告及两处公开API改版记录](../analysis/reimplementation/scan-bridge/REPORT.md)。返回`Delivery`后由调用者处理像素行、容量和期望高度；没有自动丢包、补白或spool。

### `scanner_transport.py` / `scanner_transport_simulation.py`

注入后端的有界抽象通道，当前仅提供有限内存模拟器，没有真实USB实现或生产调度器。

- 每次逻辑读取只读一帧、不读过界；物理USB接收的包对齐和spill由新增暂存层另行处理，尚未接线。短读继续，零读不是EOF，负载/调用次数/连续零进展/绝对期限均有限制。
- 写入最多两段，共用期限；短写停止、不自动补后缀或重发。确定字节数、错误和在途状态分别保留。
- claim/close本地租约不等于设备扫描资源锁；迟到仍保留已知事实，未结束/不确定I/O禁止关闭或继续读写。
- `intent_segments()`要求显式完整主头，与意图匹配后分开头/SET负载；没有默认硬件模板，不替代发送前票据验证。
- `TransportFault`保留部分字节、写入回执和有界错误标签；已settled的完整迟到帧可保留为证据，但不返回成功。
- 超时传给后端始终为正；**无法抢占卡住的回调**。真实后端仍需实现可确认的完成/取消和缓冲区生命期管理；现有可选完成接口仅支持已知通道读写的收尾，不恢复会话，不处理异常claim/close。

演示把内存读写串到分帧、事务与两行像素重组，并展示短写后本地关闭但设备锁仍不确定、未settled写入不关闭。没有真实发送、自动detach/reset/重试。详见 [抽象传输报告](../analysis/reimplementation/scan-transport/REPORT.md)。

### `scanner_session.py`

单页平板的严格离线事务配置：锁0→显式设置7→开始2→作业/页/图像事件→释放1；取消3的确认和资源释放确认分开。只返回本地`Intent`，没有设备传输或命令主头生成。

- 调用者注入确定发送、确定未发送或部分/不确定写入；本地ticket不是协议job_id。
- 控制回复与异步事件分开；早到事件不跳过尚未完成的START交换。
- 取消保留在途帧/残行，不伪装成完整图像；明确未发送的意图才能安全撤回。
- 所有权、作业结果、第一故障和清理故障分别记录。超时/返回码错误不意味着资源已释放。
- 绝对会话/命令期限、空闲期限、帧/字节与取消排空预算；时钟由调用者注入，不轮询设备。
- 已知安全条件下可显式请求失败清理；不确定所有权或失去帧同步时不盲目release/reset。

**边界**：没有自动重试、default8/reset21、ADF/多页、Windows ABI或真实传输；不会直接替代原厂准备/结束流程。协议结束不等于像素完整，Phase.DONE也可能是失败后的清理完成。详见 [事务核心报告](../analysis/reimplementation/scan-session/REPORT.md)。

### `scanner_rows.py`

根据静态消费者规则实现三种显式平板8位配置：格式6灰度、格式3/4/5独立RGB通道、格式10每行B/R/G平面，输出Gray8或RGB24像素行。仅接受已限定的stride因子1，不把其他因子或家族ADF路径自动解释为相同布局。

- `RowAssembler.push_frame()`接收成功图像帧；`push(header, chunk)`用于上游已验证的负载分片。
- `pop_row()`只取完整行，各通道保持FIFO，支持不同通道数据量不等和任意字节分片。
- 每个返回行附完整消耗源字节及非像素后缀；不删除额外整行，不自动补白、阈值化或图像编码。完整原始帧/包序仍须调用者留存。
- 默认4MiB未消费源字节预算；容量不足原子拒绝，不能丢失某个通道来腾空间。
- `finish(expected_rows=...)`可核对可靠的期望行数，但只验证输入字节完整性，不代表EndPage/EndJob。

这是严格边界的独立行处理实现，不复制原生残行路径的可疑隔字节整理行为，不宣称所有输入都与原厂执行等价。行模块本身没有USB、事务控制或WIA DIB适配；离线事务在上述模块中，仍没有实机扫描样本验证。

详见 [扫描行核心报告](../analysis/reimplementation/scan-rows/REPORT.md)。

### `scanner_settings.py` / `scanner_wire.py`

- 100字节设置块：25个大端字无损编解码，保留未知/打包字段，不使用臆造的设备默认模板。
- Windows字段更新的纯计算实现：像素/DPI换算、top/left/bottom/right顺序、百分之一英寸坐标、远端裁切、布局/颜色以及源位OR规则。
- 24字节图像子头：6个大端字、已知宽度/步长算式和其余原始字段；图像数据逐字节保留。
- 有界增量分帧：分片、拼接、异常EOF、超长声明、未知操作/状态；不自动重新同步或复位。

**不是完整扫描驱动**：这两个模块只处理字节层；限定的行重组在上述`scanner_rows.py`中。有界事务和抽象传输已有离线模型/内存模拟，真实控制传输、USB适配、解压等仍未实现，不自动裁行或补白。Windows彩色布局请求10，Linux插件为2，不能混用。模板和演示均显式标记来源；编码成功或帧EOF不表示设备请求有效/扫描作业完整。

详见 [扫描核心报告](../analysis/reimplementation/scan-core-20261104/REPORT.md)。

### `loader.py`

重写已研究的Ltwvc15u x86 `LoadLibraries` / `GetLoadedLibraries`控制逻辑：

- 两级选择位图、38个库的固定请求顺序。
- 1603个符号绑定条目的名称/序号、源模块和目标槽位；其中1个是序号1220。
- 请求计数，包括失败计数、重复请求与32位回绕。
- 已加载模块不重复解析符号；缺失库/符号不伪装成成功解析。
- 保留两个跨模块查询和返回位图中的原始遗漏。
- 向量Init/Free调用顺序、同一908字节临时对象身份及被忽略的返回值。

`LoaderBackend`是系统接口边界，当前只提供`simulation.py`中的内存模拟器。`VectorScratch`只有大小和对象身份，没有猜测图像/向量结构，也不声称真实临时内存初值为0。

`loader_unload.py`已新增独立卸载控制核心，复用此装载/报告状态；保留原始uint32计数、清理顺序和8个未清零槽的事实。**仍未实现/验证**：1603个SDK函数本身、Windows DLL搜索/装载规则与导出ABI、结构化异常、并发语义。1个绑定条目不等于1个已复刻的SDK函数。38个引用库中只有16个在当前CAB提取内容中找到，模拟成功不代表其他22个库已取得。

### `wdf.py`

重写WDF版本/路径构造的正常数据流及已知错误传播：

- base36版本编码：major至少2位、minor恰好3位；超范围minor的错误处理。
- 从编码版本提取前两个WCHAR，构造`wdf<major>000`。
- 构造`<Windows目录>\system32\drivers\wdf<major>000.sys`。
- UTF-16代码单元计数、含终止符容量、截断前缀、部分输出保留。
- 区分13、87、111、122及系统/辅助函数错误传播。

默认演示输入是当前PE中的major/minor 1/9和**人工提供的**`C:\Windows`，不是读取宿主系统或声称已安装对应驱动。

**明确的边界**：

- 对可能导致原函数临时区越界的>=6位base36版本值，抛出`UnspecifiedOriginalBehavior`，不模拟内存损坏或伪造兼容返回码。
- 原目录辅助函数没有检查GetWindowsDirectoryW的正返回值是否大于容量。真实Win32在容量不足时缓冲区内容未指定；静态模拟器对这种情况显式报未建模，而不是猜一个路径或错误码。可注入明确的缓冲区结果测试控制流程。
- `WideBuffer`是安全的逻辑缓冲区，不是原生指针；参数类型/宽度在Python边界有校验。没有模拟非法指针、Windows日志、栈cookie破坏或SEH。
- 没有INF安装、注册表写入、驱动服务安装或卸载功能。

## 证据与验收

- [第一批支持核心](../analysis/reimplementation/FIRST-CORES-20261104.md)
- [扫描字节层核心](../analysis/reimplementation/scan-core-20261104/REPORT.md)
- [扫描行核心](../analysis/reimplementation/scan-rows/REPORT.md)
- [扫描事务核心](../analysis/reimplementation/scan-session/REPORT.md)
- [抽象传输与在途I/O](../analysis/reimplementation/scan-transport/REPORT.md)
- [受限同步桥接](../analysis/reimplementation/scan-bridge/REPORT.md)
- [主机完成确认](../analysis/reimplementation/scan-completion/REPORT.md)
- [全范围功能验收矩阵](../analysis/full-driver/REIMPLEMENTATION-MATRIX.md)
- 静态数据交叉核验：`tools/verify_loader_manifest.py`、`tools/export_wdf_facts.py`
- **Python550项（511+39）全部通过**；新15个C ABI场景分别经过普通/ASan+UBSan/TSan，每轮含200次传输；旧22个owner场景重跑通过。
- 新39项及三个演示在13个运行模块和自有C源码的隔离目录通过，无原厂文件或SDK清单；未改动旧Python/C owner核心。
- 62份原始证据、此前61份源码/工具和8份历史验证JSON未变；版本链继续核验已登记的4次源码转换。
- 原生正常测试、三个检查器故意失败控制、首轮36/547和旧快照3项预期失败均分开记录。全进程CPython/ctypes未作sanitizer运行，不扩大为真实USB安全证明。
- 上一传输阶段的初版71新项/385总项、修正后的73/387及预期失败日志均按历史记录保留。

新原生测试执行的是**自有C代码、真实线程/内存、合成资源与数据**；旧全套Python回归还含较早管理协议的捕获回复。不是运行原厂DLL做差分，也不是新打印机实机验证。尚未部署到Pi或接管现有打印/扫描服务。

## 来源与许可边界

本目录的算法/控制代码由本项目重新编写；数据文件保存接口名称、序号和控制常量等事实，不包含原厂函数实现、驱动二进制或图像资源。研究证据与原始反编译材料仍在`analysis/`。本轮不是双团队隔离的clean-room流程，不作该声明；原厂和第三方材料的许可不因分析而改变。
