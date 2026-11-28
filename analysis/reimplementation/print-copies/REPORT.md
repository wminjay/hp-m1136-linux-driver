# 独立双份打印：设备计数增加2，纸面待确认

新增显式设备份数编码与离线CLI入口，并在Pi完成一次固定A4/600dpi单页、两份请求。**本轮证明完整作业传输和设备报告计数增加2；纸面内容、完整性、缩放和完整驱动仍未验收。**

## 实际结果

[实机结果](execution/20261126-112334-7c003b/assessment.json)：

- 同一2807字节作业只发送一次，native rc0、count_known=1、raw_count=2807，没有补发或软件复制页面。
- 发送前两次PAGECOUNT均为5761；12轮后续观测显示5761→5762→5763，最后增量为2。期间状态码为10023，末次变为10407；ONLINE全程TRUE，不把它描述成FALSE→TRUE的变化。
- child/root/SSH实际wait均为0，接口release/handle close/context exit有正常返回，pending=false。共28次原生read、29次write，其中28次为固定查询、1次为作业。
- 原CUPS socket/path/service与AirSane四项active服务全部恢复active/running；旧首次打印注册目录、批准和已消费记录未修改。
- 88项私有原始文件及清单核对一致。主机重新解析每个已完成查询的原始回复，全部与child值匹配。[当前更严格验证器再次核对](execution/20261126-112334-7c003b/host-verification-current.json)也通过。

本次已询问用户是否实际得到两张内容完整、相同的测试页，未收到答复时保持 `paper_verified=false`。PJL没有唯一请求编号，软件持有者核对也不能排除前面板操作；设备计数和观察到的状态不冒充纸面图像检查或持续全机独占。

## 编码与公开入口

[`print_copies.py`](../../../driver_reimplementation/print_copies.py)基于原有独立光栅/JBIG作业生成器，从完整像素编码每个逻辑页，再明确设置每页ZJI_DMCOPIES。`copies=1`与旧构建器逐字节一致；多页请求是每页份数模式，不宣传已验证的整文档逐份整理。

```python
from driver_reimplementation.print_copies import build_copies_job
job = build_copies_job(pages, copies=2, max_job_bytes=65536)
```

`prepare_job(..., copies=2)`与 `python -m driver_reimplementation.print_export ... --copies 2` 已接入，导出清单记录 `device_copies_per_page` 和请求的逐页顺序。CLI仍只导出私有本地文件，不提交设备。正int32是当前软件输入范围，不是已测固件最大份数；本机目前仅有1/2份的相关实机证据。

公开HPLIP hpijs `LJZjs::StartPage`把 `PrintContext::GetCopyCount()`传给UINT32 DMCOPIES。直接提取其公开SendItem函数进行[7项字段对照](field-reference-v2/result.json)，与独立12字节编码一致。这不声称整条HPijs或Windows驱动字节等价。

候选页来自原固定合成页的完整位图，源像素未改变；再次构造的单份作业仍为SHA256 `5fdd2ce82d546594c6ea2332176c30d5fe8803450bb4eb6627211ad3c8428623`。双份版本只在字节偏移118把1改为2，长度保持2807，SHA256 `56fbe2914d36e44000657e32cee349e6f35051fcc24e8c2ef448eaf3bf6d1c67`。[候选与参数](candidate-v2/plan.json)保留。

## 一次性执行与验证范围

新的独立包/root-control目录在维护前排他创建；固定源码、作业和原生库有独立摘要，未复用旧首次打印包或重置其注册表。复用已验证的空闲/服务协调与PRINT原生适配，USB实际在普通uid1000 child中执行。真实库SHA为 `c0d4d3d0b447cbe17b3c65056c4323c57c3ba366631659fdc422f152609c1860`。

[`print_copies_run.py`](../../../driver_reimplementation/print_copies_run.py)在两个稳定计数和观察到的状态范围内才发送固定作业；随后只作有界状态/计数查询。已知完整作业或没有打印尝试、且本地关闭明确，才可自动恢复服务；部分或未知打印写入不补后缀、不重放，也不能通过恢复判定。停止监测不宣称取消已提交的打印。

[本地78项相关回归](local-regression/result.json)通过，包含既有完整作业公共参考对照、PGM/PBM与文件/CLI检查，以及新份数/一次性流程。Pi[6项合成流程/恢复测试和plan预览](preparation/20261126-112130-52e2fb/ssh.stdout)通过后才执行真实打印。随后只加强主机验证器的前置顺序、原始INFO STATUS核对；相关6项专项及本次真实数据复核通过，未重复打印。Pi真正执行的版本保存在准备目录/源包，旧失败准备及参考构建记录也保留。

现有扫描准备包的源码/根控制负载仍通过当前性检查，尚未执行图像扫描；原稿信息仍待答复。下一步为纸面观察、更多模式/重复与异常恢复、独立实扫及完整Windows接口/SDK/UI/安装器，完整验收矩阵范围保持。
