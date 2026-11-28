# 状态服务器消息协议与管道客户端增量

本轮完成独立消息解码核心及Win32本地管道客户端，提供两架构部分DLL和隔离管道探针。**整个驱动尚未完成：状态窗口、原CLI/C++消息总线、监视器启动器未接入，Windows程序实际执行次数为0。** 本轮没有打印、USB、服务或队列操作，也没有独立真实扫描图像。

交付：[部分源码与四PE包](m1136-status-message-partial.zip)，81,009字节、34文件，其中21个源码/构建/许可文件。SHA256：`28136aaa16de84d44a2790636482d8bce463fa4bb4e9aa3cf13d6693210b51ae`。包内明确标为partial；[构建和调用约束](BUILD.md)、[最终核验](final-check.json)、[归档结果](package-result.json)。

新增两个独立C模块：[字段/分帧核心](../../../driver_reimplementation/native/status_message.c)与[原生管道所有者](../../../driver_reimplementation/native/status_message_win32.c)。此前370份输入中，366份原样保留，只更新4份进度文档；既有监视器生产代码未修改。本轮未把此前29项检查重新计为当前通过。

原始依据是原包x86/x64 HPM1210SM.exe的30个函数代码块及两份反编译内容，二进制和代码块摘要见[原始静态契约](original-contract.json)。关键入口为x86 RVA22b90/22d30、x64 RVA36140/36550；发请求为1eb40/2f990。没有执行原程序，静态判断不能代替Windows行为对照。

消息为五个小端DWORD：`ZLMS / category / subcode / printerid / payloadBytes`，共20字节。按声明长度先完整接收，最多保留1MiB，超出部分先丢弃，再按printerid过滤；不能在载荷中间直接寻找下一个头。任意分段及连续帧都由同一增量核心处理。

| 类别/子码 | 已解码字段 |
| --- | --- |
| 0/0、0/1 | ACP或UTF16LE端口名、打印机名 |
| 0/2、0/3 | DWORD jobID与ACP或UTF16LE文档名 |
| 0/4、0/5 | jobID，或severity与status |
| 1/任意 | OEM原始前缀和实际保存字节数 |
| 2/3 | status |
| 2/11 | SerialNumber文本及有效十进制blackSN |
| 2/18 | DISPLAY后的引号文本，最多80字节，空值为UNKNOWN |

未知类别/子码保留头和原始前缀，不虚构字段。例如类别2的作业事件虽然可能有DWORD载荷，原解码器并不为其添加jobID。短DWORD回退0且不推进；缺少终止符的字符串回退空且不推进。ACP文本此阶段保留编码字节，尚未转换为原C++宽字符串属性对象。

两条管道分别拥有OVERLAPPED、手动事件、API字节输出槽和4KiB缓冲，允许Next与Request并行。异步返回的即时计数不作为完成证据，以GetOverlappedResult观察实际计数；ERROR_MORE_DATA的已完成部分可继续读取。接收只请求当前头/载荷所需字节；短写、零进展、截断EOF、回调失败会阻断该会话。

Stop仅发协作信号。取消后须确认原操作完成，996/997/6/87等未知观察保留原OVERLAPPED、缓冲和句柄；Settle只观察/取消原操作，不重发、不重新投递被放弃的数据。调用方须协调Open/Settle/Close与新调用，并保持client、回调及DLL驻留直到Close成功。回调数据仅借用至回调返回，异步窗口投递须复制。关闭或释放失败保留剩余所有权，避免自动重试未知清理步骤。

原始请求发送器在两架构都未初始化头偏移12的DWORD，且无论WriteFile结果如何都返回false；新实现明确置零，临时C接口返回“确认完整写入”。其他差异包括有界字符串/字段查找、无进展读报错、无效序列号不公布数值、溢出按uint32定义、限制本地管道叶名称，以及可取消的重叠收发。没有复现原栈泄露、越界读或报告字段函数的NULL写入路径。

Win32接收端请求GENERIC_READ加FILE_WRITE_ATTRIBUTES，并要求设置消息读取模式成功；重叠API保留非空计数输出以兼容Windows7。依据：[微软SetNamedPipeHandleState](https://learn.microsoft.com/en-us/windows/win32/api/namedpipeapi/nf-namedpipeapi-setnamedpipehandlestate)、[微软ReadFile](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-readfile)。这是实现所遵守的API契约，尚无真实Windows测试结果。

验证结果：

- 本机优化及ASan/UBSan四项检查通过，覆盖36个解码场景和48个客户端场景；ThreadSanitizer一项覆盖全部48个客户端场景。[本机](host-final-result.json)、[并发](thread-sanitizer-result.json)。
- Pi普通用户ARMv6/32位GCC严格构建与84个场景通过，另复测并发收发、双向停止、未知读/写完成各19次，共162条编译/测试命令。线程是真实pthread，WinAPI仍是模型。[Pi证据](pi-summary.json)。前两次因单行缩进警告未通过的编译记录保留，最终修订重新完整执行；未降低警告级别。
- x86/x64各构建DLL与隔离探针，DLL仅导入KERNEL32的20个函数，11个导出是临时C ABI；探针导入18个函数。无CRT/TLS/延迟导入/RWX节。x64 DLL14条、探针3条展开记录，静态检查11个DLL和4个探针代码目标。[PE核验](windows-audit.json)。
- 从归档仅提取源码独立重建，四PE逐字节相同；归档源码再跑四项本机检查通过。[源码复建](source-only-rebuild/result.json)。

探针仅在本进程创建两条唯一的本地管道，验证过滤、分拆文档载荷、5000字节OEM消息、EOF和保留字为零的请求；失败时以进程退出保留未确认对象至进程边界。**探针已构建，未在Windows执行。**

接下来仍需完成状态应用的配置解析、消息分发/窗口与监视器启动衔接；HTTP映射生产端也不在本轮。完整扫描图像、Windows/TWAIN/WIA集成、SDK、安装、本地化界面及整包验收仍在完整目标中，P04/G01均未关闭。
