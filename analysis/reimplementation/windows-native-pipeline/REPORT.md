# 原生生产 TWAIN 调用链与异步取消

2026-11-28，隔离 WinPE x64 实际通过36个传输流程、60页合成图像和3个采集中取消流程，`PIPELINE_EXIT=0`。本次使用未修改的生产TWAIN入口、SCAN协议解析器、异步worker、流队列、预览/传输和DSM加载通知代码；USB对端与DSM实现为明确的测试替身。完整驱动目标保持开放。

## 范围与运行证据

基线提交`48335f80878b10891322e48ecb8c588d9aac5ddf`。测试机`M1136 Driver Lab Fresh x64`（`BB16D57D-EDD3-4CC4-BFEB-16CC5A46B71A`），WinPE x64 `10.0.19041.1288`。没有安装完整Windows、驱动或DSM，没有共享目录、网络或真实USB传递。

`test_twain_native_pipeline_source.c`直接编入当前生产`twain_capture_win32.c`；共40个生产编译单元（含该入口）。新增私有观察/配置入口只用于测试。原生产文件没有修改。唯一USB实现是`test_twain_native_pipeline_wire.c`：生成固定GET/LOCK/SET/START、页/图像/EndJob、CANCEL/RELEASE应答，维护有限序列与线程检查；没有任何设备、SetupAPI或网络实现。

客户端预加载同目录的测试`TWAIN_32.DLL`，确认进程中原先没有同名DSM。生产`twain_events_win32.c`照常执行LoadLibraryW/GetProcAddress/DSM_Entry/FreeLibrary；测试DSM只转交通知给客户端。它不实现真实DSM的枚举、协商或第三方应用支持，不应安装或复制到系统目录。

`native-final-observation.json`依据本次CUA截图人工转录，包含终态JSON和实际退出码；不是取回的guest原始日志。原始日志留在运行中的WinPE `X:\m1136pipe-r4\pipeline.txt`及`runtime.txt`。每轮使用新的RAM目录，前三轮失败记录保留，没有覆盖或把中间失败计为通过。

## 实际通过的流程

每组均覆盖BW1、Gray8、RGB24、Palette8四格式与NATIVE/FILE/MEMORY三种传输。

| 生产路径 | 流程 | 验证的合成页 |
|---|---:|---:|
| 共享纸张预览、保留三页、Accept、逐页导出 | 12 | 36 |
| 生产默认隐藏界面、流队列提前通知与单页导出 | 12 | 12 |
| 旧worker回退、单页采集与导出 | 12 | 12 |

生产默认隐藏界面启用流后端。为单独覆盖旧worker，私有`LabPrepare`的mode2只在空闲state4清空本次Source的stream backend；继续使用相同生产async分派和旧worker。mode0/1保留生产默认流后端。回退覆盖不代表原入口默认走旧worker。

检查包括真实HGLOBAL能力容器、应用线程分派、工作线程与应用线程不同、实际modeless设置/进度窗口、GDI私有位图绘制结果、三种传输的完整300×300像素/色表与内存边界、重复INFO不消费、无效MEMORY参数保留队列、Pending/EOJ及实际模块引用释放。GDI读取仅针对新建的合成位图，不采样桌面或用户窗口像素。FILE输出位于新建的自有TEMP子目录，正常流程仅清理其合成文件。

流路径允许最后一页传出时EndJob尚未到达，ENDXFER可先报告65535；客户端等待生产者终态、查询零剩余后再结束。这里没有把“页已传完”当作“整个作业已结束”。

三个取消流程分别覆盖默认隐藏流、设置预览流、旧worker回退。合成对端将首个图像read延迟1500ms；客户端确认worker仍持有首个read、尚无完整页，然后调用DisableDS。断言实际CANCEL及RELEASE各路径完成、状态回4、worker已收集、无不确定状态和遗留对端所有权；派发晚到完成消息不会通知XFERREADY。没有硬停线程或重启虚拟机。

## 测试修正与保留的失败

- r1在首次能力SET失败，尚未启动采集。新客户端此前错误地把栈地址当作全局内存句柄；改为真正的GlobalAlloc/GlobalLock/GlobalUnlock/GlobalFree。既有同步LAB的历史结论不能据此扩展为所有HGLOBAL调用形式都正确。
- r2在预览命令尚未从消息队列分派前断言worker已启动。修正为在事件分派过程中观察async_pending，保留真实异步要求。
- r3已通过12组预览和9组隐藏传输，随后在Palette8/NATIVE的ENDXFER断言失败，state6/CC0/对端仍活动。测试原先假定隐藏路径为旧worker且EndJob已到达；核对生产入口后修正客户端的未知剩余处理，并增加独立回退覆盖。
- r4完整通过上述36组/60页及3组取消。未为通过测试而修改生产实现或削弱最终像素、所有权、线程和模块断言。

双架构构建、输入摘要、PE导入、源码隔离重建和交付说明见[BUILD.md](BUILD.md)。这次没有新增Pi测试或重跑未变的生产C主机替身回归；原生Windows实际运行是本次主要新增证据。

## 尚未完成

仅x64在WinPE运行，x86只有交叉构建；没有完整Windows中的真实DSM/第三方应用、WIA服务、真实USB传输或非敏感实扫。固定合成序列未覆盖所有扫描协议、硬件时序/错误、完整参数、原完整界面、本地化、SDK和所有故障组合。模块卸载检查证明本轮路径引用归还，不是全系统句柄泄漏审计。S05/S06/L/G相关原生子门槛取得增量，整个驱动、打印/EWS其余范围、签名/CAT、安装/卸载/回滚继续开放。

结束时恢复官方系统ISO并关闭两个自有命令提示符。新机仍停在未勾选的Windows许可页，Next禁用，未接受EULA。原测试机仍paused，本轮未操作其暂停状态或磁盘。
