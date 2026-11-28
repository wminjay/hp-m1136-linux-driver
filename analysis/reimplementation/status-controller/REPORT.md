# 状态控制器、设置服务和独立状态应用

2026-11-26：本轮补上通知控制器、五条耗材历史、Windows设置服务、独立英文文本窗口和应用入口。它们已经接到上一轮的消息副本队列及接收线程，生成x86/x64程序；**整个驱动仍未完成，Windows程序执行和界面目视验收均为0。**

原始图文、本地化、全部按钮动作、默认EWS序列号/取消效果、监视器启动器、SDK与安装集成、Windows验收及独立扫描成像仍开放。Pi运行的是ARM原生C及模拟系统接口，不能代替这些验收。此前实际打印与扫描控制会话的结论不因本轮模型测试而扩大。

## 已实现的行为

[status_controller.c](../../../driver_reimplementation/native/status_controller.c)按原程序的状态范围和特例分派通知，保留AlertMask的1/2/4位规则、Status开关、按弹窗类型去重及自动/持久弹窗分类。EndDoc只关闭自动弹窗；持久弹窗等用户关闭。关闭使用实例代次检查，窗口销毁未确认时保留状态并停止重放。应用遇到EOF不伪造EndDoc，已有提示仍可关闭，随后退出。

耗材记录为CartDataVer4、5条、每条56字节，总计280字节，使用显式小端编解码，保留第4字节处的保留字段。记录包括序列号、首次时间、3个提示到期时间和4个一次性标志。替换顺序为首个空记录，否则首次时间最早者；类型4/30的冷却期为14天，类型31为20年。历史与提示标志按原流程在显示前保存。类型13没有取得原分派路径，未凭空加入。

[status_controller_win32.c](../../../driver_reimplementation/native/status_controller_win32.c)通过WINSPOOL读取/写入AlertMask和Status，并兼容HKCU `Software\Hewlett-Packard\HPLJ1210 SM`下的CurrCart、CartDataVer与CartData。读取验证类型和长度；设置写入显式请求PRINTER_ACCESS_ADMINISTER，沿用系统访问检查。各写入依次执行，后续失败时保留先前成功值并向界面报错。微软文档说明OpenPrinter默认访问级别为USE，写入打印机数据需要管理访问，因此不能用默认打开方式声称写入可用。[OpenPrinter](https://learn.microsoft.com/en-us/windows/win32/printdocs/openprinter)、[SetPrinterData](https://learn.microsoft.com/en-us/windows/win32/printdocs/setprinterdata)。

[status_gui_win32.c](../../../driver_reimplementation/native/status_gui_win32.c)使用独立英文文字和标准控件显示提示，包含Dismiss、Settings及Errors/Warnings/Information/Status复选框。它没有复制厂商图像或资源DLL，也尚未实现原程序所有动作。窗口回调状态保留到WM_NCDESTROY；DestroyWindow失败且未观察到该回调时隔离原view，不重复销毁不确定句柄。WM_NCDESTROY用于确认最终销毁的依据来自微软的[消息契约](https://learn.microsoft.com/en-us/windows/win32/winmsg/wm-ncdestroy)。实际窗口外观、键盘与辅助功能行为尚无Windows验收。

[status_application_win32.c](../../../driver_reimplementation/native/status_application_win32.c)提供独立`m1136-status.exe`入口，使用已明确修正的参数分割模式，初始化设置/历史服务、控制器、GUI及接收线程。UI每批最多处理16条副本，并释放取得的租约；批次之间泵送Windows消息，IsDialogMessage已处理的消息不再Translate/Dispatch，符合其[API约定](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-isdialogmessagea)。未知I/O、线程或窗口清理结果保留在同一进程内，未加入强杀线程或输出重放。默认EWS查询/取消hook缺失会记录missing_effects，不记为已完成。

## 验证范围与结果

| 验证 | 当前结果 | 实际边界 |
| --- | --- | --- |
| 本机8组用例 | 16个优化/ASan/UBSan方法通过，23.186秒 | 原143场景加新108场景；系统接口为模型 |
| ThreadSanitizer | 既有客户端/线程所有者2个方法通过，20.769秒 | 48+33个原有并发场景；新UI为单线程，不冒称受TSan验证 |
| Pi当前源码 | 4次编译+108场景，共112条命令通过 | ARMv6、32位指针、普通uid1000；Windows/运行时边界为模拟接口 |
| 原程序静态核对 | x86/x64共56个代码块固定哈希 | 原始EXE未执行；包含通知路由、历史、去重及收尾 |
| Windows构建 | 两架构各DLL、独立应用、隔离探针，共6个PE | 执行0次，未安装、注册或连接生产spooler |
| x64静态ABI | 109项unwind、75个代码目标覆盖 | 静态检查，不证明Windows实际调用/异常可用 |
| 布局检查 | 每架构26项偏移、4项尺寸编译断言通过 | WNDCLASSW、MSG、PRINTER_DEFAULTSW和历史记录 |

Pi当前证据为[20261127-042613-f20a59](pi-validation/20261127-042613-f20a59/ssh-result.json)，30份输入源码和6份验证输入均与当前文件一致，远端用时108.971秒，SSH全程116.483秒。更早两轮各111条成功命令单独保留，其旧布局/测试版本没有冒充当前结果。三轮合计334条命令；当前108场景分别为控制器63、设置服务22、GUI回调13、应用生命周期10。Pi未打开USB、修改服务/队列、打印或读取私人图像；未使用root。

核对SDK时修正了Windows MSG布局：x86为28字节、x64为48字节。微软Learn页面显示lPrivate字段，但实际[SDK头文件](https://raw.githubusercontent.com/microsoft/win32metadata/main/generation/WinSDK/RecompiledIdlHeaders/um/WinUser.h)将其置于_MAC条件内，Windows构建不包含该字段。断言检查整个布局及字段位置，避免只检查总大小。

| PE文件 | x86字节 | x64字节 |
| --- | ---: | ---: |
| m1136_status_gui_partial.dll | 34816 | 38400 |
| m1136-status.exe | 35840 | 39936 |
| test-status-gui.exe | 8192 | 9216 |

部分DLL提供37个临时C导出，不声明兼容原C++ ABI。DLL/应用/探针分别导入49/57/20个函数；构建不依赖CRT启动代码，静态检查覆盖入口、导出、导入、节权限、ASLR/NX及x64异常展开信息。精确哈希见[x86构建](windows-x86/build-result.json)、[x64构建](windows-x64/build-result.json)和[静态审计](windows-audit.json)。

## 交付与复验

[部分交付包](m1136-status-controller-partial.zip)为213559字节、62个文件，其中源码/说明/许可证47个、PE6个。SHA256为`fd6bc0494788befe49e8305d18bb97c650da64c335fdf0e8da000f4245817b05`。不含厂商可执行文件、图像或资源DLL。构建和未来隔离运行方法见[BUILD.md](BUILD.md)。

交付验收从归档内提取源码，在独立目录重建两个架构的6个PE并逐字节比对，再执行包内16个本机测试方法；结果记录在[source-only-rebuild/result.json](source-only-rebuild/result.json)。此项证明包内源码可复建当前产物，不是Windows执行结果。

未来Windows隔离探针使用自己创建的命名管道，并以模拟打印机/历史服务驱动真实USER32窗口。它准备检查设置打开/应用、关闭提示、窗口销毁及注销类；目前没有运行，不能写为通过。独立应用会使用真实spooler/兼容HKCU设置，亦未在Windows执行。

上轮405份固定输入中，401份保持原哈希，只修改4份进度说明；旧生产模块和旧测试不变。新增20份根目录源码/测试/构建输入及7份阶段脚本/说明，总计432份当前输入固定。最终源代码、包、报告与证据链校验见[final-check.json](final-check.json)，可运行：

```sh
.venv/bin/python -B analysis/reimplementation/status-controller/verify_final.py
```

## 仍需完成

状态中心仍缺默认EWS初始序列号查询、设备取消、监视器启动器、原图文/本地化/完整操作与Windows交互验证；同步spooler调用在慢/远程队列上的响应性也未验证。完整驱动的Windows集成、SDK算法/接口覆盖、安装交付及独立扫描输出必须继续分别验收。本报告只关闭本轮新增实现和可复建证据的整理，不关闭[全范围复刻矩阵](../../full-driver/REIMPLEMENTATION-MATRIX.md)中的完整目标。
