# P01/P02：显式Gray8渲染、几何变换与完整离线打印链

验证时间：2026-11-09 20:54:50 +08:00。**本轮真正补上灰度到1bpp的限定渲染功能，不是完整Windows渲染复刻或Pi实机成功。**

- Python **961项（938+23）通过**，0失败/错误/跳过；新增23项隔离通过，其中20项无原生参考程序依赖。
- 328组几何/存储方向/量化组合与新编写的C测试模型一致；另有Gray8→JBIG→作业取图→公开解码器回解。
- 完整4961×7016合成Gray8图已走通渲染、压缩、PJL/ZJS组装及回解；**回解等于渲染后的二值位图，不是恢复原始灰度**。
- 没有Pi联系、设备访问、打印扫描、HP DLL/插件执行、新下载或服务修改；没有读取原始用户扫描/照片。

## 1. 新发现：派生编码器把MX改成16

上一阶段核对的是`AbstractEncoder`基类构造字段，不能止步于此。本轮继续检查`ZjbigEncoder`构造函数0x10017bd0，保存[原始x86指令](windows-derived-encoder.asm)：

| 地址 | 指令 | 意义 |
|---|---|---|
| 0x10017c8d | `mov byte ptr [esi + 0x58], 0x10` | **MX从基类0改为16** |
| 0x10017c91 | `mov byte ptr [esi + 0x5a], 3` | order=3 |
| 0x10017c95 | `mov byte ptr [esi + 0x5b], 0x5c` | options=0x5c |

三条指令均由验证工具精确检查。旧报告/源码没有覆盖或改写：基类证据仍成立，但不等于派生类完整配置。**已有两种固定模板codec的MX仍为0，没有实现自适应模板移动，不能称为此派生配置的完整复现。** 最终M1136运行参数依然需要继续追踪/实测。

`flipPage`目前在保存伪代码中可见标志读取及短stride路径的末DWORD掩码；尚未因此证明它对应哪个完整旋转/镜像语义。新RenderPlan的几何操作是明确自定义的合同，不冒充该Windows字段的ABI映射，也不照搬原码的短行补零行为。

## 2. 新渲染API和精确语义

代码：[`print_render.py`](../../../driver_reimplementation/print_render.py)。新代码按GPL-2.0-or-later提供，与已有GPL codec路径组合；没有复制厂商渲染代码。其他原厂/公开参考材料的许可边界不变。

```python
GrayRaster(width, height, stride, row_order, data)
RenderPlan(rotation, mirror_x, left, top, method, threshold, phase_x, phase_y)
render(source, settings, plan, *, stripe_height, codec) -> RenderedPage
```

### 源数据和几何

- 输入明确为单通道Gray8，0黑、255白，`data`必须是不可变bytes。宽高1…65535、stride≥width、总源数据≤64MiB，长度严格等于stride×height。缺行、额外尾部或可变输入直接拒绝。
- `row_order`必须是`top-down`或`bottom-up`；它描述存储行序，不自动增加视觉翻转。
- 原GrayRaster对象及**全部原始字节，包括每行padding**，由结果保留。padding不当灰度像素，也不从证据对象删掉。
- 先按源x方向镜像（显式bool），再顺时针旋转0/90/180/270度，最后以显式left/top像素位置放入MonoPage画布。
- 变换后的全部源像素必须放得下，否则拒绝。没有裁剪、自动fit、缩放、插值、猜测DPI、图像修复或缺失像素填白。
- 画布尺寸/位置由调用者指定；未覆盖画布以及DWORD对齐区域明确初始化为0（白）。这是显式新页面合成，不是补齐缺失源图。画布像素边界不能冒充打印机物理边距/可打印区。
- 输出仍受既有64Mi像素、8MiB紧凑位图预算及明确codec/L0约束；未实现RSS硬上限、CPU截止时间或生产取消API。

### 两种确定性量化

1. **threshold**：整数阈值1…255显式给出；`gray < threshold`输出1，否则0；phase必须0。
2. **bayer4**：threshold必须None；采用明确的4×4秩矩阵：

```text
 0  8  2 10
12  4 14  6
 3 11  1  9
15  7 13  5
```

各格阈值`8 + 16*rank`，phase_x/phase_y各0…3。相位锚定于**放置后的目标画布坐标**，不是原始存储行或旋转前坐标。黑0全部置位、白255全部不置位；中灰128在完整4×4周期中8点置位。

输出位图MSB-first、1表示标记、0表示白。设备实际墨点极性、光学响应、gamma/色彩管理仍未核验。**这些转换是有意有损的**；原灰度源与渲染结果严格分开，不能把JBIG的无损回解宣传成灰度无损恢复。

### 不宣称HP/Windows半色调等价

公开LJZjStream选择`FED`、`HTBinary_open`及黑色映射表；ColorMatcher有RGB映射插值，Halftoner使用`HPRand()`、行方向和误差状态。本轮只静态核对这些区别，**没有把新threshold/Bayer4当成HPLIP随机FED、原厂色彩变换或Windows渲染输出**。HPLIP映射后的墨量域也不能与本API的0黑/255白灰度域混淆。

## 3. 测试不是只拿自己解自己的数据

- [`test_print_render.py`](../../../test_print_render.py)覆盖固定黄金图案、所有256灰阶、四方向非对称小图、镜像先后次序、bottom-up、真实行padding、显式白画布、Bayer相位、尺寸拒绝、预算及源对象不变。
- Python实现按源像素遍历并计算目标位索引；新[`render_reference.c`](../../../tools/render_reference.c)按目标坐标遍历、反算源坐标，以位公式计算Bayer秩而非复制Python矩阵。
- 200组固定种子随机几何/数据、128组全部旋转×镜像×相位组合逐字节对照。全套和隔离重复同一集合，不累加成656组不同输入。
- 此C模型是**本项目另写的合同oracle**，不是厂商渲染器、独立外部实现或形式证明；两个遍历方法仍可能有共同概念错误，黄金样例和公式检查用于降低该风险。
- 新模型普通及ASan+UBSan各1个构建；16组旋转/镜像/方法组合无诊断。检查器只覆盖C模型，不覆盖Python、整个CPython或设备；无新TSan构建。
- 新渲染位图进入既有独立JBIG和作业组装后，使用已核验的公开JBIG-KIT参考程序解码。该解码不是新自写渲染器在“自我还原”，也不证明原厂半色调一致。

[首次23项测试](tests-first.log)、[首次源码](source-first/)与首次构建/验证日志保留，均通过，没有虚构失败或隐藏修复。旧codec/作业/扫描源码完全未动。

## 4. 整页灰度到完整字节作业实测

正式[灰度作业文件](runs/20261109-045424-505651/gray-to-job/)为纯合成灰阶渐变、条带及对角线，不涉及用户私有图像。0700目录、0600文件；权限不是加密或同UID隔离。

| 项目 | 实际结果 |
|---|---:|
| 灰度源 | 4961×7016，34,806,376字节 |
| 编码栅格宽 | 4992，末31列为显式DWORD对齐白区 |
| 紧凑位图 | 4,377,984字节 |
| JBIG（两行TP、MX=0） | 57,348字节 |
| 完整离线PJL/ZJS作业 | 57,703字节 |
| Python渲染墙钟 | 2.178228秒 |
| Python压缩＋组装墙钟 | 5.954830秒 |

新C模型位图、Python渲染位图、从作业恢复的JBIG解码位图完全相同。原始灰度PGM单独保留；这不是灰度回解相等。作业HID的填充按公开编码结果的确切长度区分，未去尾零猜长度。

测试运行在Darwin arm64、Python3.13.5、Apple clang21；Python3.11仅语法解析。此规则合成图的时间/压缩比不代表照片、Pi或完整PDF栅格化性能；尺寸接近A4/600dpi也不是实际设备可打印区域验证。

## 5. 来源链与复现

- 135份旧源码/工具/基线未改，140份当前源码快照；7条历史修订继续核对，没有新增旧源码修订。
- 62份原始证据、21份历史validation JSON、107份当前参考文件、32个旧二进制、此前参考构建的4个对象和1份生成C++核对。
- 20份旧合成文件继续核验，新增6份私有灰度/位图/JBIG/作业文件另记。
- mapped普通24/ASan+UBSan 23场景、旧10/20/15/22原生套件及故障正向控制使用已核验旧产物重跑，原先未知状态保留与覆盖限制不变。
- [validation.json](validation.json)、[validation-first.json](validation-first.json)与run内记录相同；[完整首次验证日志](validation-run-first.log)保留。

```text
run: analysis/reimplementation/print-render/runs/20261109-045424-505651/
validation SHA256:
61681a9a376ed38d67e415b4410695b1ca0fd8cca24b81de3d76815e5f5818be
```

```sh
cd /Users/jamie/m1136-power-research
.venv/bin/python tools/validate_print_render.py
```

保留参考源码、前阶段原生产物和证据文件。新验证器只生成本阶段run，不调用旧固定输出验证器main或覆盖其JSON。

## 6. 完成门槛仍未关闭

已有明确Gray8渲染与完整离线输出，不再把“渲染”笼统写为完全缺失；但仍缺：

1. Windows/HP半色调、颜色/灰度映射、MX=16及ATMOVE、flipPage与最终设备参数契约；
2. PDF/字体/图像容器或CUPS栅格输入、缩放、真实可打印边距、完整纸张与份数语义；
3. 真正USB输出、跨服务独占、设备状态/作业完成与不确定写入处理；
4. 单独授权后的Pi预检、参考/独立作业及真实纸面验收，和另行的Windows ABI/SDK/TWAIN/WIA/UI/安装验收。

本轮只落实P01/P02的限定可运行渲染，没有宣称整项关闭或整包完成。
