# 原生异步模拟器 → 身份票据 → 通道／扫描桥接

最终验证：**2026-11-07T23:22:27.986951+08:00**。

这轮把新的原生异步／包接收路径接到现有 `BoundedChannel(recovery=True)`、`ScanBridge` 和行重组器，跑通合成单页及失败收尾。**仍无真实USB、Pi访问、扫描、服务变更或部署；不是完整驱动。**

## 实现路径

```text
调用者显式发送／读取
  → 未修改的 ScanBridge / ScanSession
  → 未修改的 BoundedChannel / CallTicket / Completion
  → 新 AsyncSimulationBackend
      ├─ 当前精确票据、一次传输、有限恢复、不可变证据
      ├─ NativeTransfer → ctypes → 自有C模拟ABI → 原生异步核心
      │                                      → C callback → events返回屏障
      └─ PacketReservoir → 逻辑prefix／保留spill → 原有分帧及行重组
```

新增文件：

- `driver_reimplementation/scanner_usb_backend.py`
- `driver_reimplementation/scanner_usb_bridge_demo.py`
- `test_scanner_usb_backend.py`
- `tools/validate_usb_bridge.py`

适配器直接组合公开的 `NativeTransfer` 与 `PacketReservoir`，**没有把 `PacketLink` 的独立操作/恢复账本再套一层，也不修改旧通道的私有标记**。`PacketLink`仍是原先的另一调用者驱动接口。新backend要求显式可信模拟库和显式packet_size；claim只有本地Python租约，不创建真实USB父资源树。合成WRITE默认完成其显式输入；READ必须明确提供脚本，脚本耗尽是错误而非EOF。它们不构成真实设备模板或成功确认。

旧运行文件仅有一项明确修订：`scanner_usb_sim.py` 的 `NativeTransfer.close`、`PacketLink.close` 各在“此前已经关闭”的分支补做幂等的Python保留表移除。**不改变签名、不新增native调用、不强制释放在途资源**。旧版保存于 `baseline/driver_reimplementation/scanner_usb_sim.py`，验证器按旧哈希和精确的两处文本变更核验。其余80份此前源码/工具未变，所有C核心、ABI和现有桥接/完成接口均未改动。

## 验证结果

- **47项新增Python测试 + 原616项 = 663项通过**，零failure/error/skip。
- 原10个模拟C ABI、20个异步C、15个内存ABI、22个owner场景，分别在普通、ASan+UBSan、TSan构建重跑通过；本轮没有新增C场景计数。模拟ABI每轮另含200次串行传输，注册表归零。
- 47项新测试在只复制15个运行模块、自有C/header和libusb公开头文件的临时目录通过，无原厂DLL、伪代码、SDK manifest或扫描图像依赖。
- 实际向测试子进程自身发送SIGINT，覆盖ctypes里的C等待；保留未完成传输，明确打开合成门后确认迟到完成，桥接仍为FAILED。
- create/submit/pump/copy/close/forget六个C边界各测调用前后中断；另测cancel前后中断、buffer take、packet accept、返回丢失和三层Python保留表移除中断。取消不重复，接收不重复，spill不翻倍。
- 3个故意错误的sanitizer对照均产生预期非零诊断，不计入正常成功数。

检查器只覆盖自写C程序/核心/共享库，**不是整个CPython/ctypes、真实libusb、内核或设备的检查**。运行环境仍是Darwin arm64、Python3.13.5、Apple clang21；Python3.11只作语法检查，Linux/Pi/Windows及Pi1性能未验证。有限测试不证明所有调度或任意provider安全。

## 四个实际执行的合成演示

| 演示 | 结果 | 不能推论的事情 |
|---|---|---|
| 正常单页 | 控制序列 `[0,7,2,1]`；5次native WRITE（SET头/100字节body分开）及11次native READ；`abcXdefY` → 两行 `abc` / `def`，原始源字节及padding保留；协议和本地租约正常结束 | 不是扫描硬件或完整图像配置验证 |
| 协议CANCEL | `[0,7,2,3,1]`；不完整源`abc`保留，排空的`X`不偷偷补成像素；host cancel调用数为0 | op3不等于libusb取消 |
| 主机传输取消 | 取消被接受时仍pending；明确开测试门后，原LOCK写最终累计count为7；本地关闭后scanner ownership仍为POSSIBLE | host取消/本地关闭不证明扫描锁已RELEASE |
| 迟到ACK读取 | 原32字节ACK被保留，失败会话不重放、不复活，ownership仍为POSSIBLE | 不能把收尾阶段的原始字节当作已交付ACK |

“正常单页”的协议结果仍是 `protocol-complete-not-pixel-validation`；演示使用`ScanJobSettings(tuple(range(25)))`这份明确的合成模板，不是设备默认值。另对这份极小合成行数据断言像素和源字节，没有把会话完成自动当作通用像素完整性证明。

## 票据、字节与所有权

- 每个逻辑read/write先绑定当前**同一CallTicket对象**；复制/外来票据不能取消或收割它。已尝试的调用不可再次发送。每次SET分段各有自己的票据。
- READ票据上限是逻辑长度，native容量按包大小取整。测试包含一次512字节物理接收分成32字节逻辑头和480字节body；以及一次164字节物理数据中的两帧，仅一次native接收。buffer调用的证据指向原物理接收证据，不伪造新native完成。
- SET头已确认32字节、body在途的测试中，body最终累计count为7，**不是39，也不是增量**；短头/带错误的全长头都不发送第二段。未知count保持未知，定态且未知可以证明host操作结束，但不证明命令成功。
- 已缓冲ACK/spill阻止下一OUT，已接收LOCK ACK的所有权事实保留，未发送的SET不会被错误记作已执行。这个检查看不到设备/OS尚未交付的旧数据，也可能保守阻止协议CANCEL。
- 在原有poll里得到“完整ACK + 传输错误”时，旧桥接可更新所有权事实但立即FAILED；在失败后的reap才得到字节时，不重新分帧、不回放、不更新会话阶段。这是两个不同边界。
- 原始native状态、全初始化诊断buffer、packet receipt、逻辑prefix在释放前缓存。OVERFLOW即使actual看似有效也不交付图像字节，诊断零字节不当作图像补白。
- `history`保存原始接收/本地来源证据，不证明成功交付。释放耗时导致迟到时，原始native完成可有效，而`last_result`和上层TransportFault保留逻辑返回超时；不能要求原始C状态词替Python外层截止时间背书。

## 预算和故障收尾

- 每个backend最多4096个已接纳逻辑调用，加一份拒绝记录；4MiB保守证据容量预留。排队脚本最多1024项/1MiB数据，全局最多64个保留backend。不会静默逐出旧证据；这些不是整个进程RSS或全部副本的上限，也未按真实A4页的吞吐/内存验证，较大页可能被预算拒绝。
- 正常逻辑调用最多发起一次native操作、调用一次events；多次逻辑短读由旧通道既有预算控制。每次回调绝对期限涵盖准备、状态观察、复制和释放；事件调用前重新计算剩余时间。
- 恢复首次建立不可延长期限，最多8次reap、一次cancel；外层通道也有自己的更早期限和计数约束。低层直接使用NativeTransfer仍只有单次预算。
- 取消接受、NOT_FOUND、函数返回都不代替callback加events退出屏障。失败后只有显式收尾，不自动开测试门、补发短写、重置、clear-halt或发送RELEASE。
- `dispose()`可保存已经quiescent的事实并做本地清理，但**不pump、不cancel、不修复通道UNKNOWN/inflight**。仍pending时拒绝。测试夹具在耗尽预算后显式打开合成门并直接完成底层观察；这是测试清场，不是生产恢复。
- Python不能抢占卡住的原生调用。无finalizer、跨线程接管或超时强制free。库继续持有进程生命周期dlopen引用，注册表为空不等于卸载或全进程内存归零。旧异步C故障套件仍有一份故意不释放的未知slot，范围与新模拟ABI注册表不同。

### 尚不支持的恢复边界

1. **在Python backend的bind入口之前就被中断**：backend从未登记该精确票据，reap拒绝凭外来对象重建关系。通道保持隔离，不能据“没有本地native对象”擅自清除其inflight。
2. **claim/close返回被中断**：当前只有本地租约，显式dispose可以完成本地清理，但不更改通道UNKNOWN。需要今后有正式身份/资源事实的恢复API，不能旁路旧通道私有字段。
3. 真实libusb context/device/interface、独占事件使用者、OS/service仲裁、设备身份和陈旧回复归属均未实现。新适配器不是生产USB后端。

## 首轮与修正记录

- 首轮新37项全部通过，`source-first/`及`tests-first.log`保留。
- 复查增加两项期限测试，旧实现出现2个预期断言失败：状态查询耗时没有压缩后续pump预算，及native释放耗时未计入最终返回期限。修复后39项通过，日志保留。
- 加入更多边界测试后，第一次完整验证为**660项**，保存在`validation-first.json`及`runs/20261107-071319-469389/`。
- 随后复现并修复新backend的“closed=True后、保留表pop前中断”问题；该次**661项**验证单独保存在`validation-661.json`及`runs/20261107-071709-512177/`。
- 同类问题也存在于旧NativeTransfer和PacketLink，分别复现后保存旧源码、仅修补已关闭分支的幂等移除。最终新增47项，总计**663项**。
- 隔离目录中，首轮adapter运行3项现测试得到3个预期断言失败；另以旧NativeTransfer/PacketLink运行2项得到2个预期断言失败。两组均零测试错误，不是ABI错配、导入失败或私有布局变化。

## 复现与来源链

```sh
.venv/bin/python tools/validate_usb_bridge.py
.venv/bin/python -m driver_reimplementation.scanner_usb_bridge_demo \
  --library analysis/reimplementation/usb-bridge/runs/20261107-072213-781522/libsim-normal.dylib
```

最终记录：[validation.json](validation.json)，运行目录`runs/20261107-072213-781522/`。验证器直接重跑旧测试，**不调用会覆盖旧报告的阶段验证器**。

62份原始证据、11份历史验证JSON保持原字节；此前81份源码/工具中80份未变，1份有上述明确快照/哈希修订。4条更早的修订链仍核验。最终记录包含**86份源码/工具/基线哈希与快照、18份native库/程序哈希、10份参考材料哈希**。首轮源码、各次失败、660/661阶段结果和最终结果分别保留；不能拿旧阶段的旧源码哈希强制约束已声明修订的当前文件。

## 下一步

优先继续离线核验真实context/事件使用者及父资源生命周期，设计不绕过通道的claim/close事实恢复；完成选择性捕获/解析工具的设备无关测试，再请求分阶段硬件授权。[捕获草案](../usb-contract/CAPTURE-PLAN.md)仍未执行/批准。

整包打印编码、SDK算法、TWAIN/WIA、Windows ABI/UI、安装卸载等仍未完成。现有实机打印和扫描仍依赖HPLIP/HP插件；本轮没有替换任何已部署服务或驱动。
