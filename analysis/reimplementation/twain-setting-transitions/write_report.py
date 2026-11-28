"""Describe verified matching revisions without closing whole-driver gates."""
from pathlib import Path
import hashlib,json
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(p.read_bytes())
def matches(v):return all(hashlib.sha256((ROOT/n).read_bytes()).hexdigest()==sha for n,sha in v['source_pins'].items())
def main():
    pi=[(p,read(p)) for p in HERE.glob('pi-*/result.json') if matches(read(p))];pe=[(p,read(p)) for p in HERE.glob('PE-*/result.json') if matches(read(p))]
    assert len(pi)==len(pe)==1;pi_path,pi=pi[0];pe_path,pe=pe[0]
    packages=[(p,read(p)) for p in HERE.glob('source-*/source-rebuild-result.json')];assert len(packages)==1;package_path,package=packages[0];a=package['archive']
    report=f'''# 共享设置切换与保留页 Accept：已接通有界软件路径

整个驱动仍未完成。本轮把原格式/分辨率切换、重新扫描提示、取消回退和面板编辑重置接入实际设置窗口，并把共享来源/纸张上下文的正常 Accept 连接到逐页编辑后的保留图像。M1136默认上下文仍为平板：150dpi预览，Accept重新采集；没有修改其馈纸能力声明或执行真实扫描。

## 原行为和实际接线

原`10014990`格式处理与`10015250`分辨率处理取得768+924组指令观察，执行实际记录清理和向量flush。更高颜色级别、或主图DPI低于1200且请求超过主图两倍时，只有两个共享上下文事实都为真才提示重新扫描。取消值2保持原图、编辑和设置；其他已观察返回值按原分支继续，确认后清空整个预览批次。原CString/资源、SDK位图查询、模态返回、MFC/OS及显示/尺寸刷新是明确替身，没有宣称运行整个原界面。

RGB/256色、灰度与黑白的面板状态改变现在只清理原分支指定的记录，独立更新作业默认和当前页；普通刷新/切页不再反复清掉RGB记录。黑白切换同时禁用对比度/锐化控件，保留其后的程序通知语义。无图时的零读数与独立作业默认分开，确认清空后的界面刷新不会把默认参数也清零。颜色/分辨率连续事件按原次序同步处理，渲染/采集/DSM动作仍使用已有代次命令。

窗口计数模块引用与`callback_busy`保护空闲配置、缓存和UI原图的同步更新；模态期间公开Source重入被拒绝，窗口意外销毁或未知释放保留所有权并隔离。Source传输lease、工作线程和DSM没有移到原生窗口回调中。私有上下文由序列化适配器声明，不能当作硬件发现；重新打开Source会恢复默认平板上下文。

另24组实际`ScanToLeadBitmap`指令片段确认：共享来源且纸张探测返回真时，X/Y有效DPI固定为300。当前声明的共享预览沿用此事实；平板保持150。该片段的纸张查询/日志是替身，不是实际ADF探测、完整采集或设备能力证明。

## 保留图像的最终格式

原`CImageEdits::Apply`另32组实际控制流确认：最终输出先反色，再进入灰度/黑白转换；最终黑白参数没有预览分支的再次阈值调色板反转。SDK虚函数与转换/BW/缩放等入口在顺序观察中是记录替身。独立的原SDK行转换和原DS零亮度阈值运算另外执行，取得6份合成页参考；它们是组件组合参考，不是整个原SDK最终管线运行。

保留Gray/RGB原图现在在既有最终转换/缩放/有序编辑路径前转换到所需族。彩色转灰度/黑白直接交付，更多颜色需要新扫描时则先清空、等待New Scan；新的彩色原图随后从同一正常Accept交付。反色只作用于私有执行副本，原图及逐页记录不被反复修改。已知分配/渲染错误保留待传原图，未知释放继续隔离，不重试。

## 当前验证

- 1692份原设置指令参考逐字段/记录对照；737个实际绑定入口各运行优化与ASan/UBSan。覆盖四模式、11个DPI、四种上下文组合、模态返回、空/有图、清空/取消、默认记录保留、连续设置、模态重入/意外销毁、未知释放、重新打开，以及所有四格式×四格式×三种传输的改变后Accept、逐页不同编辑和反色转换。
- 正常/编辑保留页输出与此前冻结的采集结果对比；300dpi输入/输出的单位缩放沿用冻结像素，DPI元数据另行变化。彩色到灰度/黑白的正常及反色页使用上述原SDK转换/DS阈值参考。每个流程明确检查是否只进行必要的新预览，Accept没有额外共享模式扫描。
- 151个源码隔离方法通过，含既有完整绑定、图像、尺寸、队列及其余核心回归。全部Win32/USB/GDI/文件操作使用内存替身。 初次隔离运行的26个失败保留在历史中：旧测试仍要求切黑白保留锐化、无效分辨率必须排队。按本轮实际原指令证据修正这些预期，未改冻结像素/尺寸参考；首个Pi任务还以GCC告警拒绝了一行测试缩进，已修正并重新验证。
- 16次交叉构建产生18份PE，源码包重建逐字节一致。既有NoUI/Accept CPU/ABI共{pe['calls']}次调用、{sum(r['flows'] for r in pe['rows'])}个流程通过；这些既有PE流程未执行新的设置对话框，更不是Windows/DSM/GDI原生运行。
- Pi普通uid1000完成{len(pi['commands'])}条命令、2个ARMv6 ELF；41个生产对象O2、测试入口O0，执行737个设置流程、1692份策略对照、62个此前保留传输、9个私有核心、26个多图窗口入口、96份生产参考、8个线程、8个错误/空页以及25个绑定回归。SSH wait0、stderr为空，用时{read(pi_path.parent/'ssh-result.json')['seconds']:.2f}秒；目录`{pi['remote_directory']}`。无root、真实USB、扫描START、服务、用户文档或VM操作。
- 源码包{package['files']}项、{a['bytes']}字节，SHA256 `{a['sha256']}`。路径`{package['path']}`；见[BUILD.md](BUILD.md)。包中没有商业二进制、预编译PE或真实图像。

## 仍开放

完整共享ADF的实际来源/纸张探测、设备/资源范围与动态策略，工作线程活跃时的预览/导出，原分配器、SDK失败/异常及完整ABI、失败出队时机、其余异常TWAIN状态仍未关闭。原完整布局/本地化/菜单/焦点/键盘、所有图像操作/删除及全部无效/并发控件输入也未完成。Windows原生、非敏感实扫、打印纸面/其他模式、WIA/内核、安装卸载/回滚及整个GOAL.md继续开放。参见[remaining-gates.json](remaining-gates.json)。
'''
    (HERE/'REPORT.md').write_text(report);print(json.dumps(dict(result='written-final-matching-report',Pi=str(pi_path.relative_to(ROOT)),PE=str(pe_path.relative_to(ROOT)),package=str(package_path.relative_to(ROOT)))))
if __name__=='__main__':main()
