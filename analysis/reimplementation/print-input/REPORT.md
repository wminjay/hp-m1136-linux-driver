# P01/P02：真实 PGM 文件入口与完整离线作业导出

**本轮交付的是可运行的文件到作业入口，不是 USB 后端或 Pi 出纸验收。** 不再要求调用者手工构造 GrayRaster 或剥掉文件头；输入文件经过严格校验后直接接入已有渲染、三种 JBIG codec 与多页 PJL/ZJS。

- 全套 **1016 项（978+38）通过**，0 失败/错误/跳过。
- 新增 38 项隔离通过；其中 37 项不依赖原生参考程序。
- 两份文件通过真实 CLI 导出、渲染 C 模型对照、公开参考完整作业对照及 JBIG 解码核验。
- 147 份既有源码/工具/基线未改；62 份原始证据及历史验证 JSON 哈希保持一致。
- 没有联系 Pi、打开设备、打印、扫描、修改服务、下载新材料或读取私人扫描件。

## 1. 新代码及输入合同

- [`print_input.py`](../../../driver_reimplementation/print_input.py)：`parse_pgm()`、`prepare_job()`。
- [`print_export.py`](../../../driver_reimplementation/print_export.py)：有限普通文件读取、私有作业目录导出及 CLI。
- [`test_print_input.py`](../../../test_print_input.py)：文件边界、预算、页顺序、I/O 故障、命令行及公开参考测试。

依据仓库已有 `jbigkit-2.2/pbmtools/pgm.txt` 的 raw PGM 定义实现严格子集：

- 仅 **P5、maxval=255、单幅 Gray8**；0 黑、255 白，上到下、左到右，原采样值不作归一化、gamma 变换或色彩解释。
- 宽高 1…65535，十进制 token 最多 5 位；文件头最多 64KiB，像素最多 64MiB。
- header token 之间支持 ASCII 空白和独立 `#` 注释；要求数字后有空白，不容忍损坏 token。
- **maxval 后恰好消费一个空白字节**，之后所有字节都是像素。不能 `strip()`、忽略像素中的 `#` 或自动合并 CRLF。
- 例如 `255\r\n` 的 `\r` 是分隔符、`\n` 是第一个像素；如果调用者其实生成了 CRLF 行尾加完整 raster，将因多一字节而拒绝，不猜测修复。
- 不支持 P2、RGB、16 位灰度、其他 maxval、多图拼接或任意尾部字节。即使尾部只是一个换行也拒绝。
- 原始文件（含注释和头部）与提取的 Gray8 分开保留；不会把有损量化后的图冒充原图。

`prepare_job(inputs, settings, plan, *, stripe_height, codec, max_job_bytes)` 接受 1…32 份完整文件。所有页共享显式 MonoPage/RenderPlan，页序严格按输入顺序。全部容器、变换后尺寸和累计画布预算在渲染前核对；不裁剪、缩放、自动 fit 或填补缺失源像素。

累计源像素不超过 64MiB，累计输入字节不超过 64MiB+32×64KiB；二值画布仍受已有 64Mi 像素/8MiB 预算，完整作业最大 16MiB。保留多个表示会增加内存占用；这些不是 RSS 硬上限或 CPU 截止时间，也没有新增生产取消机制。

## 2. 可用 CLI 与输出

项目根目录：

```sh
.venv/bin/python -m driver_reimplementation.print_export --help

# gray8.pgm 须为符合上述合同、能完整放进指定画布的本地文件。
# 所有数字仅是离线参考 profile 参数，不是设备默认值或实机支持证明。
.venv/bin/python -m driver_reimplementation.print_export gray8.pgm \
  --output-dir ./new-offline-bundle \
  --width 4961 --height 7016 --resolution-x 600 --resolution-y 600 \
  --paper 9 --source 7 --media 0 --toner-save 0 \
  --codec two-line-at16 --stripe-height 128 --method bayer4
```

多页按位置参数给出多个 PGM 文件。可选明确的旋转、镜像、left/top、Bayer 相位；threshold 模式必须提供阈值，Bayer 模式拒绝多余阈值。没有 `--print` 或自动提交选项。

新目录包含：

```text
page-001.input.pgm       原文件完整副本
page-001.rendered.pbm    DWORD 对齐后的二值像素，非原灰度
...                     后续页
offline-only.job        完整 PJL/ZJS
manifest.json           输入/输出哈希、设置、渲染计划、codec、源码哈希及环境
```

manifest 明确 `transport_attempted=false`、`device_acceptance_verified=false`、灰度量化有损；没有记录原输入路径或上传任何内容。作业中的 PCL reset/PJL 前缀仍只是磁盘字节，没有被发送。

## 3. 文件 I/O 与失败行为

- 只接受可信本地目录下的普通文件；叶子符号链接、目录、FIFO、设备节点在打开前拒绝。打开另用 `O_NOFOLLOW/O_NONBLOCK`，核对 fstat 与读取前后元数据/大小，有限读取至声明大小+1。
- 元数据检查不是并发写入的原子快照；不宣称抵御恶意同 UID 路径替换、父目录/mount 变化或网络文件系统副作用。调用者须提供稳定可信的本地文件树。
- 输出只允许**新建目录**；0700 目录、0600 文件（umask 可进一步限制）。已有文件/目录/符号链接不覆盖。
- 本地普通文件短写可继续写剩余字节；这与未知 USB 写入不能重放的规则无关。零进展、错误、中断、fsync 失败或回读哈希不符均报错。
- 每个文件完成写入、fsync、读回核验后才登记，manifest 最后写入，再同步目录。失败保留原状，不自动删除或重试整个导出。
- 最后目录同步失败时 manifest 可能已经存在，**仍返回错误**；文件存在不能证明成功、断电耐久或设备执行。私有权限不是加密或同 UID 隔离。

## 4. 测试与实际文件链路

### 新增测试

覆盖所有 256 种首像素（包含空白、`#`、NUL、0xff）、所有单字节最终分隔符、CRLF 歧义、每个截断点、注释、头部上限、无效数字、源/作业预算、100 组固定随机图、三种 codec、1…32 页顺序、源字节保留、拒绝隐式裁剪、普通文件短读/短写、变更/符号链接/FIFO、零写、同步失败、读回篡改和中断，以及真实子进程 CLI 成功/失败/不覆盖。

另有三种 codec 的黄金二值图与公开参考编码/解码对照。隔离测试复制运行所需 Python 文件和许可证，不读取 HP DLL 或插件。

### 公开样图与整页测试图

| 输入 | 路径处理 | 输出作业 | 验证 |
|---|---|---:|---|
| JBIG-KIT Sandra 150×179 | 先显式生成 Gray8 测试副本；CLI 镜像、顺时针90度、Bayer相位1/2，栅格192×150 | 1,335字节 | 原文件副本、C渲染模型、参考作业和二值回解一致 |
| 既有合成 4961×7016 Gray8 PGM | 直接读取原完整文件，Bayer4/AT16，栅格4992×7016 | 56,455字节 | 以上核验通过，且与上一 ATMOVE 阶段完整作业逐字节一致 |

**保留的首轮失败：** Sandra 原文件实际是 maxval=63，首轮完整测试1016项通过后，验证器直接把它当255样图，随后被新解析器正确拒绝。没有放宽解析器，也没有悄悄把63当255。修正的是验证器的样本准备：保留原文件，用明确 `(sample*255+31)//63` 生成带说明注释的 Gray8 副本，并记录原/派生哈希与公式。此转换仅为测试准备，**不是运行时自动转换功能**。原失败日志、首轮源码及测试日志均保留。

参考解码/完整作业使用上一阶段明确修正 y-2 越界的 JBIG-KIT 参考二进制，已按旧记录核验哈希；详见 [ATMOVE报告](../print-atmove/REPORT.md)。本轮没有新编译 C/sanitizer，也未另行重跑全部独立 C 场景；全套 Python 测试仍包含使用既有原生库的集成测试。不能把它表述为新 sanitizer 覆盖了 Python 输入器或文件系统。

## 5. 复现与结果位置

```sh
.venv/bin/python tools/validate_print_input.py
```

该验证器新建唯一 run，不执行旧验证器的 main、不覆写历史阶段 JSON。当前运行：

```text
analysis/reimplementation/print-input/runs/20261109-170518-288152/
validation SHA256: dccde51b0c05429b436b289f6ed7912bb272850e4a8fe7283749900a25f5b135
```

[validation.json](validation.json)、[最终日志](validation-run-reviewed.log)、[首轮样图拒绝日志](validation-run-first.log)、[首轮37项测试](tests-first.log)及源码快照均保留。运行环境是 Mac arm64/Python3.13.5；新文件做了 Python3.11 语法解析，不是 Pi/Linux/Windows 运行证明。

## 6. 下一步及未完成项

本轮消除了“只有合成内存输入、没有实际文件到作业入口”的阻塞，但 P01/P02 尚未关闭：

1. 真正 Linux USB 输出、接口身份/独占、父资源生命周期及短写/超时/取消后的明确结果仍待实现。
2. 当前数值纸张/分辨率/来源字段仍为显式参考 profile，未完成设备物理边距、完整份数/缩放/方向语义验收。
3. PDF、字体、RGB、PNG/JPEG、CUPS raster 等入口尚未实现，严格 PGM 不是完整文档栅格化器。
4. 原厂半色调、Windows ATMOVE 启发式/延迟策略和最终设备设置仍有差异。
5. Pi 预检、参考作业、独立作业及服务协调需另行明确授权；Windows ABI/SDK/TWAIN/WIA/UI/安装另线验收。
