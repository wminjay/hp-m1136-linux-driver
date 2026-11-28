"""Write the qualified increment report from terminal build/test receipts."""
from pathlib import Path
import json
HERE=Path(__file__).resolve().parent
def main():
    pi=json.loads(next(HERE.glob('pending-compat-*/result.json')).read_bytes())
    package=json.loads(next(HERE.glob('source-*/result.json')).read_bytes())
    assert package['tests']==153 and pi['matrix_cases']==720
    report=f'''# TWAIN pending 入口与 RESET 保留所有权增量

整个驱动仍未完成。本轮修正 pending 的原状态/调用者 Count 分支，以及 RESET 后当前导出图像的释放时机；两个 TWAIN 前端共用此核心。没有执行真实扫描或原生 Windows。

## 实际行为变化

GET 在原未知页数标志为1时，按队列返回0或65535，包含原状态3/8分支；标志为0时只接受4…7，异常状态保持调用者 Count 并返回顺序错误。ENDXFER 在3/4/5/8遇到非零 Count 时保留 Count、进入6且保留列表；零 Count 返回顺序错误。这两条 END 分支都会先结算当前已知导出图像。state6的结束按原观察先清理Source待传队列，再退休当前图像；普通state7逐页传输保持原有接线。

RESET 在6/7清空队列，返回 Count0/state5，保留 EOJ 字节和未知页数标志；当前导出 lease 移入独立保留槽，不再计入待传或允许传输。后续 END、Disable/Close 或新采集前的完整清理才退休该 lease。保留原普通/预览释放路由和后台模块引用，禁止提前卸载。释放或线程/句柄结算未知时继续隔离，后续调用不再次尝试释放。回调中的公开 Source 重入仍被拒绝。

独立生产者预先持有首张页，与原导出位图/原向量不是同一种暂存布局；本轮对当前 Source 持有页也采用 RESET 保留策略。新作业需要旧后端完全退休，不能把这一策略写成整个原 SDK 分配器和跨作业对象生命周期等价。

## 原依据与验证

- 864份当前实际 DS_Entry/dispatcher/GET/END/RESET 指令观察，覆盖状态3…8、队列0/1/3、标志0/1、调用者 Count0/1/42/65535及有/无导出位图。SDK/OS/MFC/worker结算为明确替身，真实向量flush与active退休指令执行；EOJ及周边字节未改。
- 其中720组直接对照独立入口的返回值、condition、Count、state、EOJ、释放数量/顺序和RESET保留标记；另24组覆盖普通/预览路由、重复RESET、成功END、队列/保留页释放失败、禁止重入与禁止重试。优化和ASan/UBSan均通过。GET+原active位图的144份观察未直接投影到独立生产者预取表示，完整导出/失败出队时机仍开放。
- 153项源码隔离方法完成资格核对：本轮首包141项通过；保持生产代码、其余测试及参考逐字节不变，仅修订六份旧C测试后，在新源码包内重跑12项通过。复用范围和方法ID记录在源码重建目录的result.json。覆盖完整现有绑定窗口、逐页传输、流发布、设置与其余扫描回归。历史开发失败保留；修正了首次对照发现的GET标志优先级，以及旧测试假定RESET立即释放、按旧顺序释放和错误阶段注入的预期；未改冻结像素或尺寸参考。
- 4次Windows交叉构建生成6份当前TWAIN PE；独立源码包重建逐字节一致。没有在Windows/DSM/GDI中加载或运行；本轮未重新构建其余不依赖修改代码的12份数值PE。
- Pi uid1000/ARMv6以O2构建4份生产对象和4个测试入口，执行37条构建/运行命令，720份对照、24组生命周期、既有核心/有限队列/私有预览回归通过。SSH返回0、stderr为空；远程运行{pi['seconds']:.2f}秒，目录`{pi['remote_directory']}`。没有root、USB、scanner START、服务、VM或用户文档操作。
- 源码包{package['files']}项、{package['archive_pin']['bytes']}字节，SHA256 `{package['archive_pin']['sha256']}`；路径`{package['archive']}`。构建见[BUILD.md](BUILD.md)。包中没有商业二进制、预编译PE或真实图像。

## 仍开放

完整原导出初始化、GET与active预取表示、UI主图列表与当前导出的全局析构顺序、无效传输参数/失败出队时机、原SDK分配器/异常ABI、活跃worker的全部异常状态及原无限等待与当前有界等待差异仍开放。完整共享来源/纸张发现、UI/SDK、Windows原生、非敏感实扫、打印其余模式、WIA/内核、安装卸载/回滚及整个GOAL.md也未完成。参见[remaining-gates.json](remaining-gates.json)。
'''
    (HERE/'REPORT.md').write_text(report)
if __name__=='__main__':main()
