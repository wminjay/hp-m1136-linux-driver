# P01：有效JBIG压缩与紧凑页栅格连接

验证时间：2026-11-08 22:05:55 +08:00。**本轮增加了真正的受限JBIG编码器，完整驱动仍未完成。**

- 全套Python **913项（895+18）通过**，无失败/错误/跳过；18项新测试隔离通过，其中13项纯Python测试在无原生参考程序配置时通过。
- 332组有效图像分别与公开编码器逐字节对照、交给公开解码器逐位还原；另有ZJS重组回解、3组损坏/额外数据拒绝。
- T.82 §7.1算术编码固定向量通过（向量由JBIG-KIT测试源码转载取得，未另行下载/认证标准文本）。
- 完整合成4992×7016位图压缩、解码、ZJS封装通过；不代表真实可打印区域或设备接受该BIH配置。
- 未联系Pi、访问设备、打印扫描、执行HP DLL/插件或改变服务。Mac上的公开C参考程序确实编译并执行；这是测试oracle，不是运行核心调用的压缩器。

## 1. 新增代码、许可与来源

| 文件 | 内容 |
|---|---|
| [`print_jbig.py`](../../../driver_reimplementation/print_jbig.py) | 纯Python QM编码、固定三行模板、条带及BIH、接回ZJS |
| [`print_jbig_tables.py`](../../../driver_reimplementation/print_jbig_tables.py) | 113项LSZ/NMPS/NLPS表，共339个表值 |
| [`test_print_jbig.py`](../../../test_print_jbig.py) | 18项测试，含公开参考编解码对照 |
| [`jbig_reference.c`](../../../tools/jbig_reference.c) | 有界、单请求stdio实验包装；链接未修改JBIG-KIT源码 |
| [`inspect_jbig_core.py`](../../../tools/inspect_jbig_core.py) | 来源哈希、许可副本、表与Windows指令核验 |
| [`validate_jbig_core.py`](../../../tools/validate_jbig_core.py) | 新阶段验证，不调用历史验证器main、不覆盖旧阶段报告 |

**这不是零借鉴或两团队clean-room实现。** 新Python QM/模板逻辑及常量参考/移植自Markus Kuhn的JBIG-KIT 2.2，明确标为 **GPL-2.0-or-later**；修改说明及原作者归属保留。完整许可文本在[`licenses/JBIG-GPL-2.0.txt`](../../../driver_reimplementation/licenses/JBIG-GPL-2.0.txt)，逐字等于上游COPYING。它独立于HP闭源运行时，但不是独立发明算法或无许可限制的代码。将其并入发行物时必须审查组合发行与对应源码义务，不能据此给原厂材料或整个仓库重新授权。

公开来源：`https://www.cl.cam.ac.uk/~mgk25/jbigkit/download/jbigkit-2.2.tar.gz`。下载包、HTTP头、日志及解压源码保留在[`jbigkit-2.2/`](../../reference-source/jbigkit-2.2/)；[manifest](../../reference-source/jbigkit-2.2/manifest.json)记录53个文件的SHA256。

```text
archive SHA256:
3302109c93b7befbffa3cfe8bceb4355f19dea0ee7dcb5f33710b1648bf6645c
```

未核验发行签名或独立发布的摘要；HTTPS与本地哈希只记录取得内容及一致性，不声称源码可信认证。该公开参考资料不扩展2012 Windows CAB的厂商材料范围。

## 2. 精确支持范围

```python
encode(bitmap, width, height, *, stripe_height, max_output) -> bytes
encode_mono_fragment(page, bitmap, *, stripe_height, max_jbig_output) -> bytes
```

- 输入为不可变`bytes`、紧凑MSB-first 1bpp行，stride=`ceil(width/8)`。不是每像素一字节，也不隐式推断Windows DWORD stride。
- 每行末尾不足字节的无效位必须已为0；非零直接拒绝，不偷偷清除源数据。缺行、多余行、可变输入、bool/非整数维度拒绝。
- `DL=D=0`、单平面，固定三行10位上下文；`MX=MY=ORDER=OPTIONS=0`。无TP、DP、AT移动、差分分辨率层或颜色平面。
- L0/条带高度由调用者明确给出；末条带可不足L0，L0也可大于图像高度。
- 每条带重启算术寄存器，保留图像内概率状态及前两行上下文，以`FF 02` SDNORM结束。不会把条带当作独立重置图像。
- QM区间交换、MPS翻转、进位与延迟FF、`FF 00`字节转义及算术终止均已实现。自产PSCD的规范尾零处理保留FF转义；**不是删除外部压缩流的真实尾字节**。
- 维度/L0各1…65535；最多64Mi像素，输入最多8MiB，显式输出预算22字节…16MiB。预算也约束中间压缩体，并非RSS硬上限或CPU截止时间。尚无流式逐行输入/生产取消API。
- ZJS连接要求调用者提供`page.raster_width`对应的完整栅格。逻辑页宽的32位对齐部分必须由调用者明确准备，不能把缺少的图像内容补白。现有ZJS数值块和HID边界代码未修改。
- 标准PBM合成样本用0/1表示像素，编码及解码精确保留位值；**打印机实际墨点极性、页方向及可打印边界尚未据此证明**。

核心运行只需Python标准库及本地常量，不导入原厂文件、不调用JBIG-KIT动态库或进程。参考C程序仅由验证工具/测试显式调用，可信绝对路径与哈希是前置一致性检查，不是认证或沙箱。

## 3. Windows静态交叉核对

已定位的GC `JBIG_StartEx/Start/Write/End`仍是原包入口，本轮没有执行它们。GC `FUN_1008f0d8`原始指令保存在[windows-arithmetic-flush.asm](windows-arithmetic-flush.asm)：

| 指令地址 | 核对内容 |
|---|---|
| 0x1008f0ef | `and eax, 0xffff0000` |
| 0x1008f0f9 | `add eax, 0x8000` |
| 0x1008f118 | `test eax, 0xf8000000` |
| 0x1008f1d4 | `shr eax, 0x13` |
| 0x1008f217 | `shr eax, 0xb` |
| 0x1008f244 | `ret` |

条带函数0x1008f245的保存伪代码另显示`0xff`/`2`输出调用。与公开QM收尾路径相符，是静态定位依据，**不是全部算术编码、参数默认值、回调ABI或Windows输出等价证明，也不据相似性推断厂商代码许可关系**。Windows更多选项与实际M1136发送配置仍待核对。

## 4. 实际测试结果

### 有效图像与固定向量

正式测试每轮332组：231组几何/条带/7种图案，100组固定种子随机尺寸与图像，1组512×128噪声（含FF转义）。每组同时检查：

1. 新Python输出与同一明确配置的JBIG-KIT编码结果逐字节相同；
2. 新Python输出经JBIG-KIT解码，全部紧凑位图字节等于源数据。

此外，从ZJS BIH/HID重新取出自产JBIG并回解；用编码器保留的确切长度区分HID对齐填充，绝不靠去尾零猜长度。3组截断/额外数据被参考包装拒绝。T.82 §7.1固定256次符号/上下文向量得到预期32字节（含SDNORM）。

全套与隔离测试重复同一集合，不累加成664种不同图像。开发[首轮160组探索对照](differential-first.log)、[首轮17项测试](tests-first.log)及[first源码](source-first/)均保留，首轮通过；随后新增标准向量成为18项。括号明确化不改变0/1符号语义；测试helper增加显式环境参数。没有虚构先失败再修复的故事。

公开参考构建还运行未修改`libjbig/tstcodec.c`，其完整自测退出0。它的多层/多平面等测试只验证参考库构建，**不能计为新Python核心支持这些功能**。编解码对照是另一实现的可执行oracle，但共用标准/参考来源，不能声称完全独立算法的形式证明。

### 全页尺寸的合成栅格

| 项目 | 本机实际结果 |
|---|---:|
| 逻辑宽/编码栅格宽 | 4961 / 4992 |
| 高度 | 7016 |
| 编码像素 | 35,023,872 |
| 紧凑源位图 | 4,377,984字节 |
| L0 | 128 |
| JBIG（含BIH） | 366字节 |
| ZJS片段 | 692字节 |
| Python编码墙钟 | 6.118899秒 |
| Python编码CPU | 6.118223秒 |

图案是空白背景、两条对角线与规则条纹区域，熵低，压缩比**不能代表照片、文字页或随机噪声**。这是接近A4/600dpi的合成栅格尺寸，不是已核准设备可打印区。输入PBM、输出JBIG、参考JBIG、逐字节相同的解码PBM及标为不可直接提交的ZJS片段都保留在[正式运行目录](runs/20261108-060529-914675/full-raster/)，目录0700、文件0600；权限不是加密或同UID隔离。

Darwin arm64 / Python3.13.5 / Apple clang21实测；Python3.11仅语法解析。没有Pi/ARMv6、Linux或Windows运行结果，未测Pi峰值内存、耗时、连续页或实际打印。

### 原生与sanitizer边界

本轮新编译普通参考程序、ASan+UBSan参考程序、普通上游自测程序。新sanitizer参考程序在20组有效图像上完成各一次编码/解码，无诊断；检查对象为公开C codec及实验包装，**不是Python编码器、整个CPython、Windows原厂程序或设备**。无新TSan构建。

既有mapped普通24/ASan+UBSan 23场景、原10/20/15/22套件及ASan/UBSan/TSan故障正向控制以核验后的旧产物重跑。旧场景的合成资源、未知状态保留和覆盖限制不变。

## 5. 证据链与复现

- 123份旧源码/工具/基线全部未改，本轮130份当前源码快照；7条历史显式修订继续核验，没有第8条旧源码变更。
- 62份原始证据、19份历史validation JSON、99份当前参考文件哈希核对。
- 27份旧二进制核对；本轮3份正式新参考/自测产物。探索阶段的首个参考二进制另保留，不冒充正式3份之一。
- [validation.json](validation.json)与[validation-first.json](validation-first.json)一致；[首轮完整验证日志](validation-run-first.log)保留。

```text
run: analysis/reimplementation/jbig-core/runs/20261108-060529-914675/
validation SHA256:
a6ba861cfeecc933950d5f9d9590d89b1eac680ed0609a0d3dddce143e5c16bb
```

```sh
cd /Users/jamie/m1136-power-research
.venv/bin/python tools/validate_jbig_core.py
```

需要保留公开源码与旧原生产物。当前验证器为本阶段产生新run目录；不要调用旧固定输出验证器覆盖历史JSON。测试执行可生成新的私有合成图片，但不读取原始用户扫描，不上传OCR/图像服务。

## 6. 完成门槛仍未关闭

P01从“只有封装”推进到“受限配置的有效压缩→ZJS”，不是整个打印核心完成。下一步仍需：

1. 核对M1136实际BIH/条带/极性与Windows调用参数，必要时实现相应模板/预测选项；有效标准流不等于该设备接受。
2. 灰度/图像到1bpp的渲染/半色调、页边距/方向/缩放及其他P02参数，不能用合成位图替代渲染功能。
3. 有证据的完整PJL/文档作业封装、真正Linux USB输出及错误/未知写入处理；当前ZJS文件不是可直接提交作业。
4. 实现准备好后，另行提出并取得Pi只读预检及具体参考/独立打印的授权，保留现有HPLIP/AirSane服务与回滚方案。
5. Windows ABI/SDK/TWAIN/WIA/UI/安装与独立扫描等完整范围另验，Pi成功也不能代替Windows验收。
