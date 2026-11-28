# 扫描设置与字节帧核心：2026-11-04

## 本轮新增的独立实现

- `driver_reimplementation/scanner_settings.py`：100字节设置块的无损编解码、已知字段视图，以及Windows扫描线程中设置字段更新的纯计算实现。
- `driver_reimplementation/scanner_wire.py`：32字节主头、24字节图像子头、完整帧校验和有界增量分帧。
- `driver_reimplementation/scanner_demo.py`：仅用合成数据演示，不产生扫描命令或文件图像。
- 新增71项单元测试；原112项仍通过，**全套183项通过**。

本轮没有连接Pi、查询/打开扫描通道、启动扫描或修改服务。没有运行Windows驱动或HP扫描插件。新代码没有设备发送函数；现有打印/扫描仍依赖原有HPLIP/HP插件。

## 一、补充了首轮未识别的扫描入口

原`m1130wia2.dll` x86函数表从0x10001200开始，没有0x10001000。原代码在CreateThread调用处却把`LAB_10001000`作为线程入口传入。

在独立工程副本内：

1. 明确建立0x10001000–0x100011f9函数体。
2. 依据`ret 4`和线程调用修正入口类型，并修正htonl/ntohl导入原型。
3. 使用`-readOnly -noanalysis`导出新的审阅伪代码，原工程、首轮输出均未覆盖。

产物：`reviewed/supplement.txt`、`reviewed/reviewed-pseudocode.c`、`settings-worker.asm`；工具为`tools/ReviewScanLayout.java`，运行命令和脚本快照已保留。

**这不是原3个失败函数之一，而是首轮没有建立Function对象的另一个入口。** 原批次80,224个成功伪代码的补缺统计保留历史含义，不能拿“失败为0”推出全部代码已识别。本次补充入口单列，不改写首轮统计。

新伪代码仍有隐藏寄存器传参造成的局部变量表达问题，不能直接编译。独立实现采用原始指令可确认的字段更新，不复制这些未初始化变量假象。

## 二、100字节设置块

Windows 0x100036e0/0x10003810明确对**全部25个DWORD**逐个htonl/ntohl。存储布局因此是25个大端32位字，但其中有未知值和打包位域，不能宣称25个参数都已恢复。

| 字节偏移 | 当前可确认的用途 | 限制 |
|---:|---|---|
| 0x00 | Linux发送路径使用22 | 语义未命名，不猜是长度/版本 |
| 0x04 | Windows从context+0x43c更新，0回退6；Linux固定发送6 | 仅命名control_04，不强认定为通用brightness |
| 0x08 | Linux从current_contrast取值；Windows从context+0x438更新 | 不是第二个DPI；解析器不擅自限制原始值 |
| 0x0c | 分辨率；Windows写X DPI，Linux写current_resolution | Y DPI用于Windows坐标计算，但没有在这里另设Y DPI字段 |
| 0x10–0x34 | 未完整解释；Linux部分请求字为1/0，0x28为8 | 不据固定常量猜测所有字段名 |
| 0x38 | 打包值；Windows把源选择值低8位左移8位后**OR**到已有字 | 不是清零后替换；其他位必须保留 |
| 0x3c | 布局请求值：灰度路径6；Windows彩色10；Linux彩色2 | 两个客户端请求的布局不同，不能混用 |
| 0x40/44/48/4c | 请求区域：top / left / bottom / right | 先Y后X，单位为百分之一英寸 |
| 0x50/54/58/5c | 设备返回区域：top / left / bottom / right | 不足以证明物理台面尺寸或端点包含规则 |
| 0x60 | 相关发送路径中彩色1、非彩色0 | 保留其他原始值，不擅自宣称完整枚举 |

### 两套实现的重要差别

Linux插件的接收转换函数ELF 0x15e0只复制/转换20个字，遗漏偏移0x24、0x2c、0x30、0x34、0x38。Windows则转换全部25个。新编解码器保留全部100字节，**不模仿插件丢弃未使用字段**，也不把遗漏的区域自动填0。

通过原始公开HPLIP头文件编译了一个本机LP64结构布局探针，`_Static_assert`检查插件引用的current_resolution=0x600、current_contrast=0x610、effectiveTlx=0x664、effectiveTly=0x668等偏移。该小程序仅运行本项目的offsetof/printf代码，不链接或调用HPLIP函数。它核对的是LP64类型布局，不是Pi ARM32会话布局测试。

插件中的常量已从ELF独立读出：100、25.4、65536、1/65536。这与Windows像素/DPI乘100的坐标计算相互印证。

### 独立实现的Windows字段变换

`reconstruct_wia_settings(template, request)`要求显式模板，不提供臆造的设备默认设置。对非负、不会溢出的x86整数域，实现：

- 起点：`floor(pixel_origin * 100 / dpi)`。
- 远端：起点加`ceil(pixel_extent * 100 / dpi)`，再按设备报告的最大端点裁切。
- X/Y分别使用相应DPI；写回时仍为top/left/bottom/right顺序。
- control_04和contrast为0时回退6；mode=0额外强制contrast=6。
- mode=0/2选择布局6、color=0；mode=3选择布局10、color=1。
- 其他mode保留模板布局/color；源位按照原始OR规则保留。
- 所有未被原路径修改的字都保持不变。

边界：原代码只裁切远端，没有修正越界的近端或应用报告区域的最小端点；可能得到倒置矩形。新代码保留这种观察结果并提供`is_ordered`，**编码成功不代表可以发送到设备**。负数、除零及x86整数溢出域明确拒绝，不尝试重现崩溃。

Windows像素参数与Linux毫米定点参数的舍入路径不同。本轮没有擅自把它们统一为一种舍入，也没有把合成请求当作之前150dpi实机扫描的真实请求记录。

## 三、24字节图像子头

Windows 0x100029b0读取24字节，并逐个ntohl六个DWORD；Linux消息处理也作相同的六字转换。独立代码确认：

| 子头偏移 | 目前实现/解释 |
|---:|---|
| 0x00 | 格式代码，保留未知枚举 |
| 0x04、0x08 | 保留原始字，不猜作行号/行数/页号 |
| 0x0c | 保留原始字；参与插件步长乘法 |
| 0x10 | 插件在扫描开始后用于SANE pixels_per_line的宽度 |
| 0x14 | 保留原始字；与0x0c相乘为部分插件行消费者使用的步长 |

主头payload_length包含这24字节。图像数据部分长度是`payload_length - 24`；先检查至少24字节，避免短包变为负数或无符号巨大长度。

新代码仅保留图像字节，**不解压、不重排RGB、不裁行、不删padding、不补白、不生成图片**。0x0c与0x14的单独物理单位还未完整证明，乘积也不是所有格式均适用的通用规范。

## 四、有界分帧

`FrameDecoder`只接受已经从USB/其他封装中提取的扫描通道字节，支持主头/负载任意分片和多个帧拼接：

- 严格检查`ASP\x01`魔数和大端主头；未知操作/状态/字段仍保留。
- 默认负载上限16MiB，每次feed不超过64KiB；这是本项目的诊断策略，不是推断的设备协议上限。
- EOF时残缺主头或残缺负载显式报错；空feed不是EOF。
- 不扫描魔数自动重新同步、不自动重试/复位。
- 同一次feed中后续坏帧前已完成的帧随异常返回，坏数据保留供诊断。
- 图像内出现魔数字节不改变分帧；图像内容完整保留。

**finish只证明字节帧完整，不证明收到了EndJob或一页图像完整。** 主动扫描事务状态机、取消/释放、错误恢复及超时传输仍未实现。

## 五、验证与来源

运行：

```sh
cd /Users/jamie/m1136-power-research
.venv/bin/python -m driver_reimplementation.scanner_demo
.venv/bin/python tools/validate_scanner_core.py
```

完整开发验证使用Mac现有Python、pefile、Capstone及clang；运行编解码核心本身只依赖标准库。结果见`validation.json`：

- 新增71项，合计183项单元测试通过。
- 覆盖所有设置字、未知字段保留、坐标取整/裁切、布局区别、源位OR、每个分片点、逐字节输入、混合/未知帧、短图像子头、超长声明、异常EOF和固定种子的随机回放。
- 在不含原厂DLL、HP插件、反编译文件的临时目录中运行扫描演示成功。
- 62个原始证据文件哈希复核不变；代码通过Python 3.11语法检查，但未在Pi执行新核心。
- 本轮没有真实设备消息捕获样本，**所有新增字节向量均为合成数据**，并非Windows原厂执行差分或实机验收。

`layout-verification.json`记录指令转换模式和ELF常量核验；`session-layout.json`记录头文件布局核验；原文件/工具源码哈希及Ghidra快照都保留。静态检查不等于完整语义等价证明。

## 下一步与未完成范围

下一阶段应还原图像子头剩余字段、灰度/彩色行布局与增量重组，再实现有界的扫描事务和取消/释放路径。之后另行安排受控真实消息采集和回放验证，最后才接入独立传输层。

本轮没有移除HP插件，TWAIN/WIA接口、整页像素输出、SANE替代后端及打印编码核心仍未完成。最新总范围见 [复刻验收矩阵](../../full-driver/REIMPLEMENTATION-MATRIX.md)。
