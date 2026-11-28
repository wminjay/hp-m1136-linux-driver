"""Produce a report only from the current revision's terminal evidence."""
from pathlib import Path
import hashlib,json
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(p.read_bytes())
def main():
    ref=read(HERE/'reference.json');pe_path=sorted(HERE.glob('PE-*/result.json'))[-1];pe=read(pe_path)
    pi_path=sorted(HERE.glob('pi-*/result.json'))[-1];pi=read(pi_path);ssh=read(pi_path.parent/'ssh-result.json');delivery=read(HERE/'source-rebuild-result.json')
    name='driver_reimplementation/native/scan_image_list.c';current=hashlib.sha256((ROOT/name).read_bytes()).hexdigest()
    assert pi['source_pins'][name]==current and pe['source_pins'][name]==current
    assert len(pi['commands'])==1013 and len(pi['artifacts'])==9 and ssh['ssh_wait']==0 and pe['calls']==12320
    assert delivery['files']==296 and delivery['isolated_tests']==126
    pending=read(HERE/'pending-GET-observation.json');assert pending['cases']==144 and pending['EOJ_bytes_preserved_in_every_case'] and not pending['native_pending_behavior_changed']
    report=f'''# 扫描图像列表与平板预览所有权

整个驱动仍未完成。本轮补齐独立扫描图像列表核心，并接到当前平板窗口的保留原图、读取、重扫前清空与释放。共享多图的完整接收/导航/每图编辑/传输尚未接通，不能以列表组件通过来关闭完整多图或整个驱动。

原`AddScannedImageDataElement 0x10020b20`、插入快路径`0x10020ab0`、`GetScannedImageData 0x1001cd20`、首项查询`0x1001e510`、`PopFirstPendingImage 0x1001e3b0`及清空`0x1001e250`实际执行3070步对照。输入覆盖0/1/2/3/7/16/32/64项、NULL项、非尾选择、重复查询、随机混合、头部弹出及清空。原插入快路径执行995次、区间擦除157次。实际活动条目、计数、current和对象释放顺序均记录；原锁、日志、bitmap.Free、对象析构/free和memmove_s是显式替身，容量由夹具预留64项，未执行原动态分配器。

原追加不是简单地选择最后一项：它把current加一，即便原选择不在尾部。弹出始终取头部并移动活动条目，原current小于1时变成−1，否则减一；NULL项也占计数。current为−1或列表空时查询返回NULL；非空显式越界查询触发原C++异常边界，本独立API将其映射为BADVALUE，未把该适配码伪称原返回值。选择索引赋值是夹具提供的边界，不是完整MFC滚动处理验收。

原New Scan按钮入口`0x10016a40`跳到`0x100164f0`，在`0x100164f8`先调用清空，再检查子控件。该前缀另实际执行并对照。因此当前平板仍先清空旧预览，未把连续平板重扫改成多页累积，也没有给M1136增加ADF硬件能力。完整按钮验证/线程/错误分支尚未全部追踪。

新`scan_image_list`使用调用方拥有的指针数组，无分配、OS调用或全局保留状态，容量域0..65535。除活动条目外的槽位归零，保持独立实现的所有权边界；没有复现原SDK vector内存布局或未用容量中的旧值。reset逐项回调释放，只有确认成功才退休该项；失败则保留失败/未访问项并隔离，禁止任何后续查询、追加、弹出或重复释放。释放成功后直接压紧槽位，避免再通过pop取出刚退休的指针。

当前平板窗口用一项列表管理实际保留原图。prepare发布时追加，render从current读取并验证与页面一致，clear_images通过列表reset调用真正的HeapFree适配器。新增4个Gray/RGB窗口场景验证重扫恰好释放旧原图、重新发布新原图及关闭释放；另在原图HeapFree返回失败后确认不启动新扫描，禁用/关闭也不重复释放该未知所有者。现有显示cache、页面、模块引用和选中区域生命周期保持已验证的责任划分。

3070步原向量为{ref['vectors']['bytes']}字节，SHA256`{ref['vectors']['sha256']}`；原DS SHA256`{ref['DS_sha256']}`。本机最终14方法通过，优化与ASan/UBSan覆盖独立列表及每份2447个绑定场景，974个界面流程包含上述4个新增场景，既有824份参考流程仍通过。原始参考与夹具范围见[reference.json](reference.json)。

两架构16个交叉构建产生18份PE，2个绑定DS变化，16份保持。当前私有/绑定x86/x64 PE共{pe['calls']}次生产API调用通过，每份3070步原参考及10次释放失败/隔离调用。完整高地址list/storage/image/output/context指针、释放回调参数、字段/缓冲guard、栈、非易失整数/XMM和FP控制均检查；失败回调后的未访问条目不重试。结构布局由当前架构fixture提供，OS导入未执行，不能据此宣称Windows或原SDK ABI通过。

Pi以普通uid1000完成{len(pi['commands'])}条命令、{len(pi['artifacts'])}个ARMv6 ELF。O0/O2各3070步列表参考、指针/预算/别名/释放失败隔离边界通过；现有选中Layout672、裁剪2240/物理坐标360/接收几何1750及预览/zoom回归继续通过。974个界面流程、8个隐藏平板传输和824份参考流程通过。SSH实际wait0、stderr为空，耗时{ssh['seconds']:.9f}秒，目录`{pi['directory']}`。没有root、真实USB、扫描START、服务、用户文档、Windows或VM操作。

[阶段源码包](delivery/m1136-scan-image-list-source.zip)为{delivery['archive']['bytes']}字节，SHA256`{delivery['archive']['sha256']}`，含296项。126方法包内隔离测试通过，18份PE从包内源码独立重建逐字节一致。包内不含原商业驱动二进制，也不是完整打印/WIA/内核发行包。

首轮列表/主机/PE/Pi及源码包在旧reset实现上通过后，复查发现成功释放后仍经pop重新读取退休指针，随后改为直接压紧槽位。旧Windows/源码包证据保存在superseded-before-retirement，旧Pi目录也保留；它们不作为当前源码验证。一次中间PE检查混用了新私有DLL与旧绑定DS，也保留为中间记录；最终PE记录重新对当前构建运行。当前报告的主机、Pi、PE及源码包均核对修订后的源码摘要，旧原参考值未变。

本阶段源根743增至749，7个既有文件改变、6个新增，前阶段2348份冻结证据保持。用户要求的本地Git已建立，初次提交09364b7仅表示源码基线，不代表整个驱动完成；采集/机器/构建证据仍按本地边界保留。共享多图前端/传输、原构造析构/分配器/全部SDK ABI、完整UI、Windows/DSM/GDI、实扫、WIA/内核/打印剩余模式及安装卸载回滚/恢复继续开放，见[remaining-gates.json](remaining-gates.json)。

下一步接线另已取得原`CtrlPendingXfersGet 0x1001cf60`的144份观察：不同状态、队列数量、预览完成标志及工作线程等待/到页边界均执行原函数，EOJ四字节始终保留。Sleep/Wait和模拟到页为明确替身，没有真实线程/设备。当前核心尚未据此修改，状态4/5查询及EOJ保留差异留到后续传输接线，不能把这份观察算作当前原生待传队列通过。释放槽位修正已单独记录于Git提交5e4d6e0。
'''
    (HERE/'REPORT.md').write_text(report)
if __name__=='__main__':main()
