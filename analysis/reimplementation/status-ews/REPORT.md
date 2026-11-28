# 独立EWS协议、耗材查询写回与取消效果接线

2026-11-26：新增固定耗材GET、取消POST、有界HTTP/XML解码和Linux EWS会话所有者，并让Windows状态服务可显式绑定独立传输。修正初始序列号回调只能报告成败、无法把值写入历史的问题。**默认Windows EWS设备通道和自动发现仍未接上；整个驱动、Windows实测和独立扫描成像仍未完成。**

本轮没有新的USB操作、物理取消、打印、服务/队列修改或用户图像读取。原厂EXE/DLL未执行。此前设备应答只作为已保留的输入材料，由新C解析器与Python独立解码器对照，不扩大为新传输或物理验收。

## 可运行实现

[status_ews.c](../../../driver_reimplementation/native/status_ews.c)生成两个固定请求：耗材查询为`GET /DevMgmt/ConsumableConfigDyn.xml`，取消为`POST /dev/controlPanel.xml`。GET共114字节，取消报文共483字节；取消XML中按钮名为小写`cancel`。两个架构的原始`mvhlewsi.dll`模板分别提取、独立展开后完全一致，新C输出再逐字节比对。原始状态程序使用的XPath为`//ccdyn:ConsumableInfo/dd:SerialNumber`；首个匹配节点按Windows有符号32位strtol转换，零值不更新初始历史，溢出饱和到INT32边界。

HTTP以Content-Length或chunked明确结束，检查状态行、头部、分块及尾部；重复/冲突的长度、压缩正文和完成后的额外字节明确失败。查询要求HTTP200及XML媒体类型；取消按原SendResource接受200/202。**HTTP接受只表示收到应用应答，不等于物理作业已停止。** 不跟随重定向、不弹凭据框、不做认证重发或端点遍历。

XML处理识别实际ccdyn/dd命名空间，支持不同前缀、默认命名空间、作用域重绑定、注释、PI、CDATA和标准/数字实体；只选ConsumableInfo的直接SerialNumber子节点。它拒绝DTD、外部实体及不支持的编码，属于有界协议解析器。完整边界为：原始HTTP65536字节、头8192字节/64项、行2048字节；XML深度16、每元素属性16、活动命名空间12、限定名127字节、命名空间URI159个解码ASCII字节、序列号文字511字节。它没有声称替代原程序的全部MSXML/XPath功能。

每个`nse_exchange`只尝试一次写入，最多256次4096字节读取。短写、未知结果、空读、超时或坏应答均失败，不补发设备命令，不把超时当作报文结束。传输回调必须同步返回且不再访问缓冲；逐次超时不是整体硬截止。

[status_ews_linux.c](../../../driver_reimplementation/native/status_ews_linux.c)复用现有独立`du_open/read/write/close/dispose`，固定打开DU_EWS配置，保存每步返回及计数，处理失败打开已清理、关闭失败和对象未释放等路径。它不替代已有维护/服务协调器，也不提供生产CLI；后续真实使用仍要通过协调器、当前设备地址及已知结果链路，不能用新建状态对象绕过未知设备结果。

[status_controller_win32.c](../../../driver_reimplementation/native/status_controller_win32.c)新增`nsc_win32_ews`，在控制器复制服务表之前绑定借用的同步通道。查询结果进入已有CurrCart/五记录保存路径；已存在记录保留原标志与时间，非零新记录按原替换规则写回。零值/缺失节点不改历史，历史写入失败向控制器传播。查询、XML或取消失败会锁存EWS失败，后续通知不自动重放该通道请求。

临时C服务回调`serial_query`新增`uint32_t *id`输出，调用者必须重编；原C++ ABI仍未实现。DLL增加`NSCWin32EWS @38`，保留此前37个导出的序号。现有独立应用尚未建立默认设备通道，因此其缺失效果标志仍保留；不能把显式绑定接口写成默认设备联动已完成。

## 当前验证

| 项目 | 结果与范围 |
| --- | --- |
| 本机优化/ASan/UBSan | 20个方法通过，29.013秒；每模式316个场景，原251加新65 |
| Pi当前源码 | 185条命令全部通过，173个模型场景、2种请求及4种捕获分片对照 |
| 新场景 | EWS核心44、Linux所有权10、EWS至控制器/历史11 |
| 原始请求对照 | 两架构模板与新C生成的两种报文字节一致 |
| 捕获应答对照 | 3121字节旧应答，4种分片大小；新C与Python HTTP解码/ElementTree一致 |
| 原程序静态核对 | 两架构EWS导出/状态效果及64位转换/XPath辅助函数，共40个代码块固定哈希 |
| Windows交叉构建 | x86/x64各DLL、独立应用、原GUI/管道探针，共6个PE；执行0次 |
| x64静态检查 | 135条unwind、80个入口/代码指针/尾目标覆盖；无新增系统导入 |

本机最终输入覆盖57份源码/测试/协议对照材料。既有消息/客户端/接收线程测试继续通过；本轮未引入新线程或宣称新TSan覆盖。原GUI/管道探针字节保持上一阶段结果，它没有验证EWS绑定；新绑定目前由原生C与模拟系统服务的组合测试覆盖。

Pi证据以[pi-summary.json](pi-summary.json)为准。当前成功运行[20261127-050449-971fdd](pi-validation/20261127-050449-971fdd/ssh-result.json)的43份源码/数据、8份验证输入均匹配当前文件；远端283.934秒、SSH全程291.764秒，uid1000、ARMv6、32位指针。真实libusb绑定库为30660字节ARM ELF，SHA256为`8b6156a01cfa7143e9a436031889bface0e4552d98e42ca605f91f3496516e30`，只编译/链接，未执行或打开硬件。

首轮GCC `-Werror`拒绝两处条件表达式的符号转换及误导缩进，记录保留；对应修正显式化条件表达式的类型并整理格式，未降低编译警告要求。第二轮173个C场景和原始请求对照成功，随后Python对照器把chunked正文直接当XML而失败；失败没有写成整轮通过。成功轮使用现有HTTP解码器，先核验该轮已保存的180条逐项结果及41份相同源材料，再从当前源码重新执行完整验证。

## 交付与证据链

[部分交付包](m1136-status-ews-partial.zip)为278063字节、76个文件，其中源码/说明/许可证62份、PE6个。SHA256为`8c4824052b45909a6df594beeb1e4c30d8cd53f21ddbd582601a237135b4d459`，清单见[package-result.json](package-result.json)与归档内manifest。包包含当前状态模块、独立EWS/Linux源码、测试及固定协议输入，不包含厂商可执行文件或资源DLL。

交付流程从包内源码在新目录重建6个PE，逐字节比较并执行包内20个测试方法；结果见[source-only-rebuild/result.json](source-only-rebuild/result.json)。构建/接口/边界说明见[BUILD.md](BUILD.md)。源码复建证明可重复构建，不证明Windows加载、设备传输、界面或物理取消。

上一阶段432份固定输入中，418份保持原哈希，修改14份：控制器/平台接口与实现、受影响测试/链接、构建器及4份进度文档。新增10份根目录文件，并首次固定3份既有解析/捕获材料；连同7份本阶段脚本/说明，共452份输入固定。最终检查见[final-check.json](final-check.json)，运行方法：

```sh
.venv/bin/python -B analysis/reimplementation/status-ews/verify_final.py
```

默认Windows EWS通道、队列/端口自动发现及其生命周期、原EWS用户库/内核接口、完整状态界面与操作、监视器启动器和安装集成仍需继续。同步EWS/spooler调用的UI响应、Windows实机与物理取消也未验收；SDK、独立真实扫描、更多打印/恢复模式及完整矩阵目标保持开放。
