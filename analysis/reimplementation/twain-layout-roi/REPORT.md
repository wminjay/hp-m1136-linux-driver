# 原始选区、TWAIN Layout和扫描端点接线

整个驱动仍未完成。本阶段补齐Size提交到Source的原始选区：源接口不再以最后床界内ROI代替越界数字结果。UI保留有符号mils，源对象保存相应32位原始位型；公开Layout SET及普通物理输入的既有校验继续由各自入口执行。

原版`ImageImageLayoutGet 0x1001b500`实际执行，选中位图/全局ROI两条路径、state4/5/6和六种capability单位均有对照。9360份结果来自780个独立矩形，包含前阶段601个不同的原Size接受结果、负坐标、极端int32端点及单位/DPI组合。原`ConvertPixelToCurrentUnits 0x100173a0`先把负值当作unsigned32，随后经过原FloatToFix/低32位取整；因此负ROI的返回不是普通负英寸。当前`raw_unit_value`以明确binary64中间值和位提取复现，避免乘积溢出或越域浮点转整数。

原`ScanToLeadBitmap 0x1001fed6..0x1001ff89`实际执行2340组端点：有符号mils除10向零截断，flatbed底边上限1169，右边取GET返回的maximum。通用`tw_scan_endpoints`保留这个算术顺序与T/L/B/R输出。当前物理适配器为该平板使用右界850，仍核对实际GET设置；更负的端点在除十后仍为负时拒绝，未把它当作无符号USB位置。完整动态右界、feeder及负值设备/SDK行为尚未验收。

轻微越界现在可以进入已知床界内请求：例如`(-9,-1,8510,11700)`得到`(top=0,left=0,bottom=1169,right=850)`。宽高提交总是发布原始选区，排队的缩放/编辑不会覆盖它，关闭后重开也保留。Preview以整床快照执行，Accept在清除已有图像前检查当前请求；不支持的负端点不会先丢掉已有预览。

新增7个窗口场景覆盖四格式轻微越界的实际合成最终传输、两种格式负值截零的最终传输，以及越界选区重开；原有容差/负值/重置场景相应检查真实Layout位型和排队保留。现有512份Size参考的转储也改为从实际Source GET结果解码，不再直接写期望向量。

648份原DS CropImage坐标另已取回，并把原DS调用者与原`LBitmapBase::Trim(RECT*)`、`Trim(x,y,w,h)`及`L_TrimBitmap`串接执行。包装层先拒绝负像素起点/零尺寸，再进入kernel裁边；这与只看kernel允许负起点裁零不同。单独SDK648组结果为461个包装层-2002、176个kernel-11、11个CopyBitmapRect调用。字典成员查询/RecordError、尺寸访问及CopyBitmapRect为明确替身；最后一个只记录参数并返回成功，**没有执行原SDK像素拷贝**。完整selected bitmap/default/receiver坐标生命周期、编辑及传输仍需实现，不能以这些坐标与错误分支证明完整裁剪。

当前x86/x64私有与绑定PE共53080次生产核心API检查通过：每份9360 Layout、2340端点、780请求和780原始ROI发布，再加忙状态及非法参数；请求的完整48字节结果、Source不可变区域、输入/输出guard、完整指针、栈、非易失整数/XMM与FP控制均核对。Source布局由当前架构的小型无OS fixture产生，原始原包完整ABI及Windows/DSM/GDI没有运行。16个交叉构建产生18份PE，其中四个DS改变，另外14份保持。

[源码包](delivery/m1136-twain-layout-roi-source.zip)7091477字节，SHA256`be06456a24d53abee3450c60c61dce13f90878ea8f4dd879398a7916bf4b11a0`，含272个文件。隔离119项测试通过（含优化/ASan/UBSan和每构建2371绑定场景）；18份PE从包内源码独立重建逐字节一致。另有本机2项实际窗口补充验证：150×150 Gray预览旋转后输入1×1.0099英寸，原提交接受ROI`(0,-10,1000,1000)`，最终端点为`(-1,0,100,100)`；Accept被拒绝后实际重绘的DIB不变。这个补充测试及其C源码在本报告目录，未包含在119项包内方法或Pi流程中。

Pi在普通uid1000下完成921条命令、5个ARMv6 ELF及906个界面流程；O0/O2各9360份Layout、2340份端点和780份实际请求边界，并覆盖两档比例生命周期。760个既有参考流程含512份Size、19712组读数及240份图像/绘制参考；新增7个界面场景均通过。SSH实际wait0，stderr为空，耗时953.489995084秒；目录`/home/jamie/m1136-driver-builds/twain-layout-roi-pi-20261128-075903-a3dcb6`。未执行root、USB、服务、用户文档、Windows或VM操作。

原DS SHA256`da1d5d74d3bde07df85f4fe6792520712b8414766aed06e982914663d4671253`；SDK wrapper SHA256`8a58f8418efb2fa50b34172e243fd023fe540ea3dd3f9fde05424916ba3fb449`；kernel SHA256`4eed2333beb66899129f23843c7fd95adc6360b5b9aeabab9730e588c5467c5b`。原指令均在受控模拟器中执行，日志、Windows和位图边界替身已逐项标明。

新ROI测试第一次因测试预期把CAPUNSUPPORTED写成14而失败，已改用声明的13；生产实现未因此变更。PE检查器第一次因Unicorn不接受bytearray停止，改成bytes，并在最终运行前修正完整请求比较的48字节格式。预览保留补充测试先遇到mock禁止旋转重绘、继而比较了旋转前旧paint快照；改用允许更新的模式并先实际绘制后取快照，最终优化/检测构建通过。这些失败记录保留，没有改参考值迎合候选结果。早期20项本机回归跨过最后的重开/预检改动，不作为最终全部源版本证明；最终119项包内隔离和2项补充证据对应当前代码。

本阶段源根718增至725，10个既有文件改变，7个新增；前阶段2436份冻结证据保持。原完整Size/界面/本地化、多图、SDK像素裁剪和ABI、真实Windows/GDI/DSM、实扫、完整WIA/内核/打印其余模式、安装卸载回滚和恢复及整个驱动仍未完成。具体剩余项见[remaining-gates.json](remaining-gates.json)。
