# native收据的离线顺序/计数评估（不执行、不授权）

`driver_reimplementation/print_native_receipts.py`在未修改的`inspect_native_journal()`之上，增加checked-core可观察操作顺序、host计数和部分CLI收据字段的核对。

```python
assessment = assess_native_receipts(
    capsule_bytes, journal_bytes,
    stdout=stdout_bytes_or_None,
    stderr=stderr_bytes_or_None,
    reported_returncode=caller_reported_code_or_None,
)
```

只接受不可变、有界bytes，日志≤2MiB、stdout/stderr各≤64KiB；显式capsule必须与日志头逐字节一致，仅支持offline数据lane。无文件/进程/网络/设备API。四个native源文件的固定SHA仅界定源码模型，不证明日志产自这些二进制，更不授予运行许可。

## 分开的观察层

- 旧检查器：头/计划、帧长度/序号/hash chain/字段类型，保留合法前缀。
- 新模型：BEGIN、前进调用INTENT/RETURN、65536块边界、清理顺序、END、function-returned。拒绝重排、重复、计数漂移、短写/错误后继续bulk和重算hash后的不可能状态。
- `END`只是候选；若候选0，最后预算检查可以把真实函数返回改成clock/deadline/stopped。候选非0不能被最后检查改为成功。
- 最后完整帧可能未成功fsync；frame内`audit_delivered`只自述此前callback返回，当前帧不能自证自己的checkpoint。函数返回帧完整也不能证明该帧checkpoint、日志close或stdout成功。
- stdout解析其固定schema、类型、审计/记录计数、若干阶段/资源前提和退出候选；与完整trace比较相应字段，前缀只要求不能低于已记录事实。`test_*_calls`只做类型/范围校验，并明确列为**未验证其数值**的字段。
- `reported_returncode`来自调用者，绝不由stdout候选补造。它是**调用者报告的进程退出**，不是本函数观察或认证的wait结果；与stdout不同可能源于flush失败、信号或证据不匹配，不能反向改写native结果。

正常输出分类叫`selected-normal-receipts-consistent`，不是运行成功/纸面证明。其他分类明确标记reported-audit-failure、reported-final-record-incomplete、reported-close-unknown、reported-not-called、receipt-disagreement、prefix-only等，均不授予retry。

## 重要语义

- INTENT后仍有预算/停止检查，合法日志可在没有该RETURN时直接进入已有资源的cleanup。记为未返回前进意向，不把它解释为确定已调用或确定未调用。
- cleanup INTENT后的RETURN不能随意缺失再继续下一条callback；直接journal失败后native会停止后续callbacks，但必要的cleanup仍执行。因此文件前缀没有cleanup记录不能证明cleanup没发生。
- `claimed/context_opened/device_opened`是历史成功标志，不会在release/close/exit后清零。结果明确叫`historical_acquisitions`，不是live资源集合。
- 失败的取得调用也可能留下未记录的输出指针；模型允许与已返回取得调用相容的cleanup，不用失败码推出“没有资源”。成功历史标志和后续进展产生相应可观察清理义务。
- descriptor/list输出指针本身不在日志中：只有后续路径已依赖它们时才据此要求相应free；不会把这项有限检查冒充完整指针/资源证明。
- bulk只有rc为0或TIMEOUT(-7)，且actual在0..requested范围时，才进入host确认计数；其他返回即使actual为正也保持不确定。短写、timeout/其他错误、非法计数之后不能继续bulk。累计确认全字节也仍可能有native/cleanup/最终预算错误。
- stdout在transport_called=false时的`argument`只是初始化占位，不是一次真实native返回。
- 在副本上检查每个状态转换，失败才拒绝；已接受前缀不会被坏帧中的计数污染。

## 明确没有验证

这是**可观察顺序/计数模型**，不是完整native语义验证器。未检查实际控制/descriptor字节、时间/停止时刻、cached getters、所有输出指针语义、实际提交job/manifest语义、producer provenance、加载库/内核或真实设备。早期checked-core返回按源码模型接受，不声称所有组合都可由当前CLI的合法输入触发。超出模型或矛盾数据不升级结论。

数据和结果可构造，SHA不是签名；重算摘要可构造另一条相容历史。所有结果固定false：safe_to_retry、root_released、execution_authorized、no_device_activity_proven、cleanup_completeness_proven、full_native_semantics_verified、running_image_attested、dependency_closure_verified、durability_proven、device_print_verified。

## 本机验证

```sh
.venv/bin/python -B tools/validate_print_native_receipts.py
```

35个专项方法及隔离`-I -O -B`，六组**已取回**Pi fake日志/stdout/历史退出记录仅作数据输入；另用独立测试构造器形成短写、timeout、错误带正计数、非法计数、意向后停止、cleanup失败、最终预算和多块合成trace。合成trace不是新的C/ARM运行，也不是纸面或故障实机实验。

保留原始32项通过的源码/日志，再扩展stdout阶段/计数检查。新验证器继续调用未修改的占位/快照/绑定/ELF/包/全套回归，旧Mac fake/sanitizer只是原有固定产物；无新C编译、Pi联系、ARM/生产执行、真实USB、服务操作或私人文档读取。新测试位于tools单独计数；Python3.11 AST也不是Pi/Linux运行证明。
