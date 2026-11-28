# 独立 PRINT/EWS 管理读取已在 Pi 跑通

独立同步 libusb 核心和 Python 入口在真实 M1136 完成五个固定只读查询，使用接口0的OUT01/IN81和接口1的OUT02/IN82，无 HPLIP/HP 运行时依赖。SCAN接口2仅增加固定描述符配置及替身验证；本轮没有扫描图像、打印作业或设置写入。

本次采集到的结果：

| 查询 | 设备回复 |
|---|---|
| POWERSAVETIME | 15 |
| INACTIVEOFFTIME | 0 |
| INFO STATUS | CODE10407，ONLINE=TRUE；DISPLAY原文保留 |
| INFO PAGECOUNT | 5761 |
| 固定耗材GET | HTTP200；黑色K/CC388A，state=ok，brand=clone，报告余量60% |

耗材百分比是设备报告值。未知状态码不猜测含义，brand字段不作为独立耗材鉴真。PJL没有本次请求的唯一关联编号，不承诺通知/回复的全局新鲜性；原字节保留，忽略名称不匹配的完整回复，不用异步USTATUS代替INFO STATUS。

在[成功实机证据](execution/20261126-103232-bcb2e4/assessment.json)中，五次OUT分别46/48/36/39/150字节，六次IN分别33/33/34/72/28/3121字节，全部native返回0。两个context均成功release/close/exit；child/root/SSH实际wait0，四项原active服务恢复active/running。完整19项私有文件、原生返回、子进程stdout与清单摘要一致。主机再次解析全部原回复，值与child结果一致。INACTIVEOFFTIME阶段收到一个额外的完整POWERSAVETIME回复，已原样保留后匹配正确名称；没有把该33字节误认作INACTIVEOFFTIME值。

首次尝试[已知解析失败及恢复记录](execution/20261126-102913-c8bb9b/REPORT.md)完整保留：仅OUT46、IN65，收到中文UTF-8状态通知后严格ASCII解析失败，child wait2，正常USB关闭并恢复服务。修正仅对DISPLAY使用严格UTF-8，其余命令/控制字段保留ASCII；完整通知后半截下一帧等待FF完整后解码。原65字节已纳入回放，后续实测使用新包；旧包与标记不重置。

构建/验证：

- [Pi最终准备](preparation/20261126-103137-cb86f0/ssh.stdout)：ARMv6/32位真实libusb库12500字节，SHA256 `c0d4d3d0b447cbe17b3c65056c4323c57c3ba366631659fdc422f152609c1860`；123个C替身场景和16项Python接线/解析/文件模型通过，plan-only入口未加载真实库。
- [本地回归](validation/20261126-103207-de4b84/result.json)：43项通过，包括旧设备解析、管理解析/流程、实际ctypes边界、优化及ASan+UBSan的123个C场景。
- 随后收紧“open已claim但后续检查失败”的恢复分支，额外要求native release返回成功；5项runner专项通过，含此故障场景。该小改只在本地验证；成功实机记录经[当前验证器再次核对](execution/20261126-103232-bcb2e4/host-verification-current.json)通过，Pi运行时仍使用其准备目录封存的版本。

入口：`tools.management_once` 默认仅输出固定计划；正式执行由新包、已知空闲/暂停/持有者核对、uid1000 child、实际wait、关闭核对及原服务恢复组成。同步libusb timeout不是硬截止；没有任意端点、URL、自动重发、设备reset或detach。原生返回未观察到时保留缓冲，不尝试本地关闭。

本增量只关闭M01/M03/M04/U01中的固定设备管理读链路子门槛。完整状态映射、异步通知/陈旧回复关联、更多模式、控制设置写入、异常/断连/长期恢复和Windows接口仍未验收。整个驱动仍未完成；实扫原稿信息、纸面确认及Windows环境仍待答复。
