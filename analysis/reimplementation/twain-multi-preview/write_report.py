"""Write the qualified Preview report only after the final revision validates."""
from pathlib import Path
import json
HERE=Path(__file__).resolve().parent
def main():
    c=json.loads((HERE/'checkpoint.json').read_bytes());assert c['Pi_ssh_wait']==0 and not c['driver_complete']
    archive=c['source_package']['archive'];pi=json.loads((HERE.parents[2]/c['Pi_result']).read_bytes())
    text=f'''# 有界多图预览、每页编辑与物理选区：已接线

整个驱动仍未完成。本轮把原始逐页接收接入实际绑定Win32 Preview：一次已结算批次最多8幅、64MiB像素，窗口保留每页独立原图、编辑记录和物理ROI，支持水平页码箭头切页。这个预算是当前独立适配策略；没有给M1136增加ADF硬件能力，也没有关闭完整S05/S06、共享ADF或整个驱动门槛。

## 接收与所有权

Preview现在通过同一实际raw页/纸接收循环取得每幅完整页面，沿用已验证的裁剪和归一化。生产中的临时Source与已完成批次使用不同对象，避免下一页清空借用视图时覆盖已接收页。每幅页独立复制像素与mils元数据；一幅在held，其余进入7槽有限队列。工作线程结算后，Source校验结果，窗口复制整个批次，再由Source退休所有native leases。窗口自己的计数模块引用覆盖所有保留原图和显示DIB；worker的引用在已知释放后归还。

有限Preview批次在生产时不能由应用逐页排空，因此超页数/总像素预算立即合作取消，不等待不存在的消费方。已知采集或投递失败在worker内退休已知批次后返回；释放/句柄/信号不确定时保留所有者并隔离。NoUI/Accept继续使用既有活跃发布、背压与逐页传输路径。

## 每页记录与窗口

每个窗口图像对象拥有自己的像素、编辑记录、物理范围、当前ROI及原始Size数值区域。切页恢复当前页的控件和选区，不用该页记录覆盖作业默认。记录与显示DIB分开；重新渲染从保留原图开始。New Scan清空整个旧批次，连续扫描不累积成虚构的ADF输入。

实际执行原`CScannedImageData 1001c680` / `CImageEdits 10008580`构造器3组，以及`SetupSelectedImagePreview 10013e60`到实际getter的32组读数。新图像的编辑数组为空；选中控件读取该图记录，即使平板全局默认参数不同。因此本轮修正旧重扫行为：新的预览不继承旧页旋转/编辑，而下一次最终扫描的默认仍保留。原3个旋转重扫用例相应纠正；裁剪图像参考改为在新建图像后应用编辑，未改动旧冻结像素参考。

原SDK bitmap构造、存储、OS及UI setter仍是明确边界替身；该证据不代表完整原MFC/SDK运行。`1007dde6`的逐页/默认读数开关来自原共享ADF纸张分支，不能笼统等同“窗口启用”。当前绑定仍按M1136平板语义处理最终扫描。

窗口增加原1067/1068/1069/1071页码控件约定，共58项。水平up-down使用[ICC_UPDOWN_CLASS初始化](https://learn.microsoft.com/en-us/windows/win32/api/commctrl/ns-commctrl-initcommoncontrolsex)，范围和当前位置按[up-down控件语义](https://learn.microsoft.com/en-us/windows/win32/controls/up-down-controls)设置。只在代码8切页；窗口回调仅排队带session/settings代次的动作6，Source工作仍在DS入口。等待派发时保留最新切页目标，包括返回当前页。

复查发现新接线曾把连续标量编辑的默认记录按kind排序，导致“对比度→锐化”最终传输变成相反顺序。隔离副本的实际RGB传输36字节对照确认修正前失败、修正后通过；两个顺序的结果明确不同。最终版本在原控件事件顺序中独立更新每页/默认记录，派发时保持顺序。旧完成的Pi/PE/源码包均保留于本阶段历史记录，不作为最终代码通过。

平板Accept仍以全局默认和当前选区重新扫描。当前UI拥有的预览批次与Source传输队列分开；原共享图像向量、预览期间pending/export、共享ADF已编辑页面直接传输及完整RESET/END行为仍须继续接通。

## 当前验证

- 18个当前绑定/生产/线程方法，以及12个源码未变的其他核心方法通过。26个多页窗口入口分别运行优化和ASan/UBSan，覆盖四格式、像素/编辑/ROI隔离、默认与空记录、Accept、重扫、空页、容量/分配失败、未知释放隔离，以及编辑顺序和连续切页。
- 每个完整绑定构建2450个场景、974个既有界面流程及原有图像/尺寸/裁剪参考继续通过。原商业DLL不在这些独立测试中加载。
- actual native owner配合pthread的29个入口通过ThreadSanitizer；新增4个直接覆盖Preview批次的Gray/RGB、页后取消及已知生产错误。
- 16个交叉构建产生18个PE；既有NoUI/Accept私有及绑定CPU/ABI共936调用、64流程通过。新的Preview窗口未由这些CPU流程执行，更未运行于Windows/DSM/GDI。
- Pi普通uid1000完成397条命令、5个ARMv6 ELF；O0/O2各运行26个多页、29个native入口、96份保留生产参考对照、8个线程检查及8个错误/空页组；另有25个当前绑定回归和33个通用流入口。SSH wait0、stderr为空，目录`{pi['directory']}`。无root、真实USB、扫描START、服务、用户文档或VM操作。
- 337项源码包的145个隔离方法通过，18份PE逐字节重建一致。归档为{archive['bytes']}字节，SHA256 `{archive['sha256']}`。不包含商业二进制、预编译PE或真实图像；构建见[BUILD.md](BUILD.md)。

## 仍开放

原共享ADF已编辑图像传输、Source/预览向量与pending/export的完整桥接，全部图像操作/删除及控件输入、格式/DPI重扫提示、原完整布局/本地化/菜单/焦点/模态错误，SDK对象/动态分配/异常及失败ABI，设备大范围/高DPI限制继续开放。Windows原生、非敏感实扫、打印纸面/其他模式、WIA/内核、安装卸载/回滚及GOAL.md其余要求仍需完成。参见[remaining-gates.json](remaining-gates.json)。
'''
    (HERE/'REPORT.md').write_text(text)
if __name__=='__main__':main()
