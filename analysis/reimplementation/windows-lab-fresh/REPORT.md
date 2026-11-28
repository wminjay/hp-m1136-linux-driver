# 新隔离测试机与首次已核验 WinPE x64 界面运行

本轮在新的Windows PE x64中实际运行TWAIN合成测试，通过**12个流程、36页**，并修复生产窗口的WM_DRAWITEM结果返回。完整驱动仍未完成：WinPE不是已安装的完整Windows，WIA模块没有成功装载，x86原生、生产异步/DSM、真实扫描与驱动安装/卸载仍开放。

## 新测试环境

经UTM正式图形界面创建`M1136 Driver Lab Fresh x64`，UUID `BB16D57D-EDD3-4CC4-BFEB-16CC5A46B71A`。使用Q35/ICH9、x86_64模拟、2核、4096MiB、独立64GiB虚拟盘、UEFI。保存前核对并关闭剪贴板、目录共享和主机USB共享，移除虚拟网卡。未配置真实设备转发、测试账户、口令或主机共享路径。

原机`BDC3CA04-069D-4028-8525-97170877F939`始终保持paused；没有恢复、停止、克隆、导出或读取其受保护磁盘/配置。新机创建及介质挂载均用正式GUI，状态通过正式CLI查询，没有使用AppleScript或直接更改VM文件。

官方LTSC评估ISO重新读取并核验4898582528字节，SHA256 `e4ab2e3535be5748252a8d5d57539a6e59be8d6726345ee10e7afd2cb89fefb5`，与此前微软来源收据相同。新机最初错过光盘启动提示进入UEFI Shell，经固件Boot Manager选择DVD并按键启动，进入Windows Setup/WinPE `10.0.19041.1288`。直接输入UEFI路径未成功，后续使用固件菜单；未以重启旧机或强制停机处理。

## 实际原生验证与修复

WinPE的交互命令窗口实际启动了两个x64客户端。只读测试ISO包含本项目已核验的LAB数据源、客户端及WIA模块/客户端；测试日志位于新机的X:临时RAM盘。结果经CUA控制台画面读取，**没有把画面转录描述为从来宾复制回主机的原始日志**。`native-*-observation.json`注明这种证据形式，`media*.json`固定每次载荷的具体PE摘要，失败及最终载荷均保留。

1. 首轮在`native preview draw callback`失败，pixel0/method0、state5、condition0、transport0。实际绘制回调虽然返回TRUE，但对话框消息结果为0。现在生产代码在完成所有GDI/嵌套调用之后、返回TRUE之前，将DWLP_MSGRESULT写为1。x86导入SetWindowLongW，x64导入SetWindowLongPtrW。依据[微软DLGPROC规则](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nc-winuser-dlgproc)和[WM_DRAWITEM结果契约](https://learn.microsoft.com/en-us/windows/win32/controls/wm-drawitem)。本轮还在客户端自建位图中心预写绿色哨兵，再调用真实窗口绘制，避免把未绘制的初始位图当作成功；不采样屏幕或其他窗口。
2. 第二轮越过绘制检查，在BW/FILE的DIB位深断言失败。已有生产BMP编码器对所有格式写BMP24；只修正测试对FILE位深的预期，保留逐像素和长度核对，没有改变生产编码器。
3. 第三轮完成前11个流程，最后的Palette8/MEMORY在state7查询色表，被已有接口以condition11拒绝。测试改在第一块MEMORY GET之前的合法state6查询色表；未放宽生产状态规则或移除颜色检查。
4. 第四版实际输出`result:passed`，profile为`native-User32-GDI-synthetic-TWAIN`，flows12/pages36、TWAIN_UI_EXIT=0。四格式×三传输的全部流程、每页每像素、预览内存位图、重复INFO不消费、无效MEMORY不消费、队列/EOJ、真实设置窗口销毁与模块卸载检查全部通过。输入仅含合成端点色与不对称棋盘，不宣称任意图像或全部原厂UI/SDK等价。

WIA客户端各次返回2，即LoadLibrary未成功；WinPE系统目录实际查询`WIASERVC.dll`得到File Not Found。该文件是生产模块的必需导入。因此当前环境不能证明WIA模块/服务集成，不能把WIA客户端启动计为WIA通过，也未将原厂或其他系统DLL复制进去绕过依赖。

该原生结果使用有限同步合成提供器，实际调用Windows User32/GDI/Kernel32/Comctl32。生产USB、生产异步线程与DSM加载器不在LAB中。实际硬件、完整Windows客户端/服务、安装、签名和恢复必须另验；先前原机两个自动探针的未知执行状态没有因此被重新判定。

## 当前源码与构建验证

生产改动只涉及设置窗口消息结果及相应API声明/构建导入；测试和构建器同步更新。7项专项本机方法通过（优化、ASan/UBSan、原预览像素、导出暂存和设置流程），总用时270.56秒。模拟GDI会清零消息结果槽，UI检查要求回调结束后重新得到1，覆盖必须在嵌套调用之后设置结果的顺序。本轮未重跑完整155方法，也没有新增Pi运行；先前Pi结果不冒称覆盖这个新Win32调用。

两种架构的生产数据源、LAB数据源及客户端共6份当前PE均构建成功。生产/LAB数据源的新SetWindowLong导入、机器类型、ASLR/NX、DLL重定位及LAB没有真实传输/线程导入已检查。x86仅交叉构建，未在来宾运行。

源码包424项、7915712字节，SHA256 `126f4ca37e8b9e5b8d51baf79a07b5e9bcd9ee016225e40d895121946348b0cf`，路径`source-delivery-01/m1136-native-draw-result-source.zip`。仅从该ZIP在新目录重建6份PE，全部逐字节一致，另重跑独立目录的1项完整预览解码方法通过。源包不含PE、Windows安装介质、账号或凭据。构建与限定运行步骤见[BUILD.md](BUILD.md)，详细摘要见`delivery-result.json`和`audit-result.json`。

## 完整系统安装的确认停止点

原生验证后，在同一新机恢复官方安装介质，关闭本轮命令窗口并选择Windows 10 Enterprise LTSC Evaluation。已到实际微软许可页（页面显示June2021版本），接受框未勾选。电脑操作工具的Computer Use Confirmation Policy把接受EULA列为当次确认动作：`Accepts a legally binding agreement`。已请求用户对这台新机的本次许可/安装作出确认，尚未收到答复，未接受许可或继续写入Windows系统。

此确认仅针对新机；无需改变原机的暂停状态。期间保留WinPE RAM日志及当前页面。完整WIA、x86、生产异步/DSM、非敏感实扫、其余打印/SDK/内核、签名、安装/卸载/回滚和整个GOAL.md仍需完成。
