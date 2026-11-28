"""Write the stage report only after actual terminal Pi and delivery results."""
from pathlib import Path
import json
HERE=Path(__file__).resolve().parent
def read(path):return json.loads(path.read_bytes())
def main():
    pe_path=sorted(HERE.glob('PE-*/result.json'))[-1];pe=read(pe_path)
    pi_path=sorted(HERE.glob('pi-*/result.json'))[-1];pi=read(pi_path);ssh=read(pi_path.parent/'ssh-result.json')
    delivery=read(HERE/'source-rebuild-result.json')
    assert pe['result'].startswith('PASS-') and pi['result'].startswith('PASS-') and ssh['ssh_wait']==0
    assert delivery['isolated_tests']==122 and delivery['files']==284
    report=f'''# 四格式像素裁剪、接收几何与预览接线

整个驱动仍未完成。本阶段新增独立无分配的`scan_crop`核心，执行像素/物理坐标裁剪及EndPage接收几何，并接到当前预览采集后、颜色转换/缩放/编辑之前。此前只记录CopyBitmapRect参数的缺口已有实际像素指令证据；完整选中图像坐标归一化、多图和Accept生命周期仍开放。

原SDK的RECT Trim包装层、坐标重载、`L_TrimBitmap 0x1000a440`、`L_CopyBitmapRect 0x1000a270`、行复制循环`0x10009e60`、Get/PutBitmapRowCol及行地址/黑白移位指令串接执行。2240份像素参考覆盖BW1、Gray8、RGB24和index8，包括1296×1754整页及边界/随机矩形。原行读写各17855次、packed移位2238次，CopyBitmapRect1255次。这里真实运行了原行地址和复制指令；resident分配/释放、CRT内存原语、TLS及bitmap字典仍是明确替身。原完整分配器、调色板所有权、其他格式及SDK ABI没有因此验收。

原DS CropImage接到实际SDK像素路径，另有360份mils参考。转换按原X-DPI处理两个坐标轴，保留正数半入、负数向零取整；包装层拒绝负像素起点/空矩形，kernel裁右/底边。当前核心把原语义失败返回为通用condition1，资源或预算非法返回BADVALUE，失败不发布plan或写输出。精确原地像素和页面别名受支持，其他重叠在写入前拒绝；输出保留lease、DPI和类型。黑白尾字节保留原移位后的未使用低位，规范化行填充为零。

原`EndPage 0x10020c00`执行1750份接收参考。物理宽高按pixels×1000/X-DPI截断；横向超宽居中，纵向先按整数半差收窄，再把top归零，实际裁底部。奇数差保留额外一个mil。GetWidth/GetHeight、窗口消息、日志和AddScannedImage等边界使用显式替身；未运行完整原图像列表或窗口。

当前预览使用已存在的整床150dpi快照，在USB终态并关闭后原地裁剪，再进入后续颜色、索引、阈值、缩放和编辑。64份新窗口参考组合四格式、八方向和两种超界图像：1296×9横条与5×1760竖条。参考执行原EndPage、DS裁剪/SDK像素、fit、重采样、空间编辑及viewport组件；窗口存储和OS边界有替身，不能据此宣称完整原UI或GDI像素通过。实际绑定窗口的绘制参数和DIB与这64份参考逐字节一致；重复绘制、改方向并转回仍从同一保留原图重算，扫描启动次数保持1。

新竖条参考揭示旧预览模型遗漏：原fit可能请求零宽/零高。实际`L_ResampleBitmap 0x100364a0`通过原分配路径拒绝零尺寸并返回−11，已有位图不变；原CopyBitmapToPreview记录失败后仍继续把保留的cache复制到窗口。独立4份失败/拷贝序列证据支持这一行为。当前`tp_plan`改为在零fit请求时保留源尺寸，冻结fit向量仍记录原始请求，不改原向量。8份每PE的`tp_prepare`检查验证四格式保留尺寸；所有可能画成零尺寸的最终viewport/GDI行为仍开放。

原最终apply线程`0x10026e20`的4个分支另有指令追踪：无图时不处理，有图且flatbed时只Apply全局编辑列表，feeder分支才先CropImage。图像查询、阈值、编辑和Crop调用在这份分支追踪中是记录替身；它不等于完整原传输运行。当前8份隐藏平板传输特意保留未裁剪的1296×9或5×1760尺寸，完成MEMORY/ENDXFER/disable/close，避免把预览裁剪错误扩展到该分支。

最终本机19方法通过，包含裁剪优化/ASan/UBSan、预览、比例窗口和绑定回归；每份完整绑定构建2443场景，其中970个UI流程。两架构16项交叉构建产生18份PE，4份变化（绑定DS和preview DLL），14份不变。当前私有/绑定x86/x64 PE共{pe['calls']}次生产API调用通过，每份检查2240像素、360物理坐标、1750接收几何及1117份成功的分离/原地复制；完整指针/lease、页面字段、输入输出guard、栈、非易失整数/XMM和浮点控制均核对。PE在CPU模拟器执行指定接口，没有Windows OS/DSM/GDI运行。

[阶段源码包](delivery/m1136-scan-crop-source.zip)为{delivery['archive']['bytes']}字节，SHA256`{delivery['archive']['sha256']}`，含284项。包内122方法隔离测试通过，18份PE从包内源码逐字节独立重建一致。包内不包含原商业驱动二进制，也不是整个项目所有打印/WIA/内核成果的完整发行包。

Pi在普通uid1000完成{len(pi['commands'])}条命令、{len(pi['artifacts'])}个ARMv6 ELF；O0/O2各2240像素、360物理坐标、1750接收几何、原预览和1500份zoom corpus通过。970个UI流程、8个隐藏无裁剪传输及824份参考流程通过；既有19712组尺寸读数、240份预览图像/绘制参考保留，新64份裁剪预览加入。SSH实际wait0、stderr为空，耗时{ssh['seconds']:.9f}秒，目录`{pi['directory']}`。没有root、真实USB、扫描START、服务、用户文档或VM操作。结果为当前源码的真实Pi执行，不是仅复制二进制。

原像素向量11765611字节，SHA256`b5de88907cc36f2b1bde166217bdc3c6cebb3f8e2fb491ca3cf7d93c1990faeb`；mils37943字节，SHA256`4c7e14876d76ab5aa828a2285009b95f03d9237ec1d2fa35e1e7ea7e913f5bca`；接收28000字节，SHA256`99dafc9c1f99699cbaf2eeef770e8fe9c5b2984c4e564b6f252412d51302473c`。新UI向量708576字节，SHA256`da870f1ab189eab8cececd2b14edfaf134499593c95c3ee1772c24525dfa4b2a`。原DS、wrapper、kernel哈希及实际事件计数见[reference.json](reference.json)。

检查器的中间失败均保留：原大页参考先耗尽较小指令预算；直接把零fit请求送入重采样模型曾导致CPU异常，随后按原失败保留序列修正；旧空间夹具513尺寸上限不适合保留的高图，当前阶段夹具扩大了有界buffer范围，未修改旧冻结夹具；初次UI检查在gold文件生成前启动，后续完整运行通过；分支追踪脚本字段名与继承的deque冲突后改名。当前PE初次20M指令预算在整页复制中耗尽，保留原ABI/guard断言，仅提高本阶段预算至200M/60秒后通过。预算/夹具修正没有更改参考值来迎合候选；零fit保留是本轮明确的生产行为修正。

本阶段源根725增至737，10个既有文件改变，12个新增；前阶段2374份冻结证据逐项保持。下一步仍需实现选中图像/default区域及归一化mils发布等完整生命周期；现有UI通过ts_extent派生物理边界，在部分舍入点与原EndPage区域仍有数mil差异，不能宣称完整坐标等价。完整原UI/多图/SDK ABI、Windows原生/DSM/GDI、实际扫描、完整WIA/内核/打印剩余模式、安装卸载回滚和恢复及整个驱动仍未完成。[remaining-gates.json](remaining-gates.json)列出剩余项。
'''
    (HERE/'REPORT.md').write_text(report)
if __name__=='__main__':main()
