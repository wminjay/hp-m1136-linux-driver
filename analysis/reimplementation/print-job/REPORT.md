# P01/P02/P04：两行典型预测与多页PJL/ZJS离线作业

验证：2026-11-09 09:29:13 +08:00。**新增实际编码功能及限定完整作业字节组装；尚非完整Windows驱动或Pi实机成功。**

- Python **938项（913+25）通过**，0失败/错误/跳过；25项隔离通过，其中18项无需原生参考程序。
- 两行TP编码283组输入/条带对照；另有51组完整作业对照、4次作业内图像回解及3组损坏流拒绝。
- 整页尺寸合成栅格＋第二小页组成的两页作业，与公开参考路径逐字节相等，两页均解码还原；Mac组装/压缩约3.62秒，不是Pi性能。
- 本轮没有新下载、Pi联系、USB/usbmon/netlink/sysfs访问、设备打印扫描、HP DLL/插件执行或服务变更。

## 1. 为什么增加另一种JBIG配置

上一阶段的三行模板、order/options=0是真实有效JBIG，但不能据此假定与Windows或设备实际路径一致。本轮追踪SD编码器构造函数0x100175a0，原始x86指令确认：

| 地址 | 指令 | 字段 |
|---|---|---|
| 0x10017754 | `mov dword ptr [esi + 0x54], 0x80` | L0=128 |
| 0x10017761 | `mov byte ptr [esi + 0x5a], 3` | order=3 |
| 0x10017765 | `mov byte ptr [esi + 0x5b], 0x5c` | options=0x5c |

构造伪代码另有DL/D=0、P=1、MX/MY=0及宽高字段；序列化函数0x10017900读取对应区域。保存[构造函数指令](windows-bih-constructor.asm)、[首次局部序列化转储](windows-bih-serialization.asm)及[扩大范围转储](windows-bih-serialization-expanded.asm)。首次局部转储末尾有不完整指令，保留而不冒充完整函数核验；自动检查只对表中3条完整指令作精确断言。

`0x5c = LRLTWO(0x40) | TPDON(0x10) | TPBON(0x08) | DPON(0x04)`。在D=0、单平面下差分层TP/DP标志没有差分层可作用；新实现支持两行模板与基础层典型预测，不因此实现了差分层。

**这是构造默认值，不是最终M1136设置的实测。** `FUN_1000bb40`还有`atmove/minAtMove/maxAtMove`配置，GC StartEx会处理参数及重新输出BIH；这些路径、回调ABI、翻页与实际像素极性未全部关闭。不能把默认对象字段直接称为Windows实际输出或设备兼容结论。

## 2. 新的可运行功能

### 两行典型预测：`print_jbig_tpb.py`

[`编码器`](../../../driver_reimplementation/print_jbig_tpb.py)沿用原QM/概率表，旧编码器未修改：

```python
encode(bitmap, width, height, *, stripe_height, max_output) -> bytes
```

- 单平面、D=0、固定两行10位模板，MX/MY=0、order=3、options=0x5c；L0由调用者显式提供，不偷偷默认128。
- 首行以全0假想前行判断典型行；后续行仅在与真实前行完全相同时使用典型预测。其作用是压缩已给出的完整像素，不是补白或猜测缺失行。
- TP上下文0x195、相邻LTP标志比较、跨条带LTP/概率状态及前行保持，算术寄存器按条带重启。特意覆盖L0=1及条带两侧重复/变化的行。
- 紧凑不可变MSB-first位图；不足字节的尾位必须已为0。与旧codec相同的维度、64Mi像素、8MiB输入、最高16MiB输出预算；不是RSS硬上限或CPU截止时间。
- 不支持动态AT移动、SDRST、其他order/options组合、差分层或颜色，不声明覆盖所有Windows编码选项。

模板/TP逻辑参考移植Markus Kuhn的JBIG-KIT 2.2 `jbig.c`，**GPL-2.0-or-later**，与上一QM模块一样不是clean-room。保留来源、修改说明及[完整GPL文本](../../../driver_reimplementation/licenses/JBIG-GPL-2.0.txt)。核心运行不调用公开C程序或HP插件；发行仍需核对组合许可/对应源码义务。

### 完整但受限的离线作业：`print_job.py`

[`作业组装`](../../../driver_reimplementation/print_job.py)提供：

```python
RasterPage(settings: MonoPage, bitmap: bytes, stripe_height: int, codec: str)
build_job(pages: tuple[RasterPage, ...], *, max_job_bytes: int) -> bytes
```

codec必须明确选`three-line`或`two-line-tp`。每页由输入位图重新压缩，**不接受外部不透明压缩体混入“有效作业”接口**。页宽、高、dpi、纸张/来源/媒体数值、toner_save全部由调用者提供；没有从未验证的设备默认值补参数。

有据的字节顺序来自HPLIP 3.22.10实际LJZjStream路径：

```text
ESC E + UEL + @PJL ENTER LANGUAGE=ZJS LF
JZJZ
START_DOC
  START_PAGE + BIH + HID... + END_JBIG + END_PAGE
  ...更多页...
END_DOC
```

- 继承的`jobAttrPJLAllowed()`返回false，LJZjStream未覆盖；因此该路径不添加用户名、时间、JOBNAME等PJL字段。接口也不接受任意PJL文本，避免命令注入。
- `LJZjStream::EndJob()`覆盖基类，只输出END_DOC；**没有凭别处的PJLExit常量猜加EOJ/UEL尾部**。
- `ESC E`是此公开路径已有的PCL reset命令，不是USB reset；本轮只是生成字节，从未发送。后续真实提交仍需独占、明确授权及设备影响说明。
- 单色、单面、每页设备份数1；START_DOC保留上游collate=0、pagecount=0、duplex=1。pagecount=0在这里表示未指定，不是测量到零页，不能代替本地已知页数。
- 1…32页；聚合最多64Mi像素、8MiB输入；整个作业（包括PJL、所有块头、填充与END_DOC）不得超过显式的16MiB以内预算。大于此范围需要未来流式接口，不能声称支持任意页数。
- 输入必须包含完整DWORD宽度对齐后的栅格，不推断/填补缺行；返回值只有在所有页完成时给出，失败不返回半个作业。无文件、网络、设备或后台进程I/O，无取消/重试/传输语义。
- 旧ZJS代码、旧三行codec、扫描/传输代码均未修改。

这是**限定公开参考配置的完整字节作业**，不是完整GDI/PDF渲染器、Windows监视器实现或可无条件交付设备的作业。两种codec混合页的离线对照不代表设备支持运行中切换。

## 3. 可执行对照而非自我编解码

[`inspect_print_job.py`](../../../tools/inspect_print_job.py)保存并提取公开源码的原函数，在记录内存输出的最小环境中编译：

- Encapsulator：StartJob、Send、两种addToHeader、sendBuffer、Cleanup；
- LJZjStream：addJobSettings、StartPage、Encapsulate、FormFeed、EndJob；
- 原始SendChunkHeader/SendItem等helper、ZJS枚举及Reset/UEL常量；
- 未修改JBIG-KIT C编码器/解码器。

原HP公开源码版权/许可说明保留在生成的C++内。替换的是类型/对象环境、记录sink、明确拒绝的彩色分支，以及mono下返回NO_ERROR的sendBlankBands边界；不是整个hpcups filter，也不链接闭源插件。参考端通过基类指针实际调用覆盖后的EndJob，避免把基类尾部误当ZJS尾部。

正式每套测试：

| 检查 | 数量/内容 |
|---|---|
| TP配置图案/条带 | 224组，含非整字节宽、首行、128上下界、L0>高度 |
| TP随机配置 | 50组固定种子 |
| LTP跨条带转换 | 9组L0，对重复/变化/回零序列 |
| 完整作业 | 50组1…4页，含两种codec及参数变化 |
| 真JBIG跨HID边界 | 1份512×1100噪声作业，首个HID恰65536字节，完整作业对照并回解 |
| 作业内回解 | 另外3页，以编码器保留的确切长度区分HID填充 |
| 损坏流 | 3组截断/额外字节/配置不匹配拒绝 |

283组TP输入/条带检查同时做编码字节相等及解码像素相等。全套和隔离测试重复该集合，不累加成不同样本数；同图案可能产生相同像素，计的是测试组合而不是唯一图像数量。解码与编码oracle均来自JBIG-KIT，存在共同来源，不能视为完全独立算法的形式证明。

[首轮24项测试](tests-first.log)全部通过，首次源码保存于[source-first](source-first/)；随后新增真实64KiB跨块用例成为25项。首次构建和最终验证也通过，没有人为编造故障修复记录。

## 4. 整页尺寸、两页完整字节作业

实际运行保存于[`valid-full-job/`](runs/20261108-172848-101070/valid-full-job/)，0700目录/0600文件（不等于加密或同UID隔离）：

| 项目 | 第1页 | 第2页 |
|---|---:|---:|
| 编码尺寸 | 4992×7016 | 64×9 |
| codec | 两行TP | 原三行 |
| 源位图字节 | 4,377,984 | 72 |
| JBIG字节（含BIH） | 2,193 | 34 |
| 从作业取出回解 | 与输入逐字节相等 | 与输入逐字节相等 |

整个PJL/ZJS作业 **2,835字节**，与公开参考输出完全相同。Python压缩/组装墙钟 **3.616648秒**、CPU **3.615349秒**。第1页延用上一阶段低熵对角线/规则条纹合成图；此压缩比及耗时不能代表照片、随机噪声或Pi。约A4/600dpi的栅格尺寸也不是已核准设备可打印区域，测试纸张/来源数值不冒充设备推荐配置。

保存实际输入/解码PBM、两份JBIG、`offline-only.job`与`public-reference.job`。作业内取图的真实压缩长度由验证端公开编码结果提供，并断言去掉已知长度后只有恰当HID填充；没有用去尾零猜长度。此检查不是任意外部作业的通用解析器。

## 5. 构建、回归及证据链

- Darwin arm64、Python3.13.5、Apple clang21实际运行；Python3.11只作语法解析。Linux/Pi/Windows未运行。
- 新公开参考普通与ASan+UBSan各1个可执行文件，另有4个C对象。新检查器在20组图像各编解码一次，以及1份三页作业上通过；范围仅公开C/C++参考与记录包装，不是新Python核心/整个CPython/实际设备。无新TSan构建。
- 旧mapped普通24/ASan+UBSan 23场景，原10/20/15/22套件以及ASan/UBSan/TSan故障正向控制，均使用核验的旧产物重跑；已有未知状态保留等限制不变。
- **130旧源码/工具/基线全部未改**；135当前源码快照；62原始证据、20历史validation JSON、104参考文件、30旧二进制核对。7条历史修订保持，无新增旧源码修订。
- 12份此前合成图片/文件哈希继续核验；新作业8份私有文件另记。
- [validation.json](validation.json)、[validation-first.json](validation-first.json)与正式run记录一致；[首次完整验证日志](validation-run-first.log)保留。

```text
run: analysis/reimplementation/print-job/runs/20261108-172848-101070/
validation SHA256:
32e5b09117fb0152e1b5729bb666e16539f7f68a079c1017d0e9c0d7536befd1
```

```sh
cd /Users/jamie/m1136-power-research
.venv/bin/python tools/validate_print_job.py
```

需要保留旧源码/原生产物及公开参考源码。验证器只写本阶段新run及当前指针，不调用历史验证器main或覆盖旧阶段JSON。

## 6. 尚未关闭的功能与下一步

1. 新增的是SD构造字段相符的固定模板分支，不是全部Windows实际参数；继续核对ATMOVE、flipPage、像素极性及最终配置。
2. 已有完整限定PJL/ZJS组装，不再把它统称“完全缺失”；还缺灰度/彩色源到1bpp的渲染/半色调、真实边距/方向/缩放及完整纸张/份数语义。
3. 未实现真正USB打印后端、跨服务独占、设备回复关联及不确定写入收尾。完整字节作业不等于实际提交/完成成功。
4. 工具准备后另行授权Pi只读预检、参考作业及独立作业；本轮不触及现有HPLIP/AirSane服务。Windows ABI、TWAIN/WIA、SDK、UI、安装及独立扫描验收仍另列。
