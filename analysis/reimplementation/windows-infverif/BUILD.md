# 构建、交付与核验

本轮只修改安装元数据、打包约束、拒绝回归和说明，没有修改或重编译生产C。复用`wia-installation`的x86/x64 DLL收据；打包器重新核对每项源码、DLL摘要、架构、导出与独立CLSID。

`delivery.py`已用项目`.venv/bin/python`实际执行：当前树和独立解包源码树分别装配候选，ZIP逐字节相同；候选INF与原生InfVerif r2载荷摘要相同；独立源码树的6项安装测试通过，包括拒绝旧DIRID路径与错误注册表类型。没有新增PE执行、ARM测试或C回归声明。

| 交付 | 字节 | SHA-256 |
|---|---:|---|
| `delivery-01/m1136-wia-inf-repair-source.zip`（62项，含源码清单） | 124237 | `277885141a0779acce354b1a2eeb6557a17a646a915d390650e7720d2143fdcd` |
| `delivery-01/candidate-current/m1136-wia-scanner-unsigned.zip` | 80083 | `c3ced319c5f85348438aa2340a7f3e883fe631787c204b2cef75ca21ef7b511b` |

源码包排除了EXE/DLL/SYS/OBJ/LIB/CAT与微软工具。候选包含项目既有DLL，没有CAT、签名或安装证明；其打包器字段`INF_WDK_verified=false`表示打包器本身只做项目规则检查，不导入本阶段外部原生观察收据。原生结果和保留警告以[REPORT.md](REPORT.md)为准。

`build_media.py`仅在macOS生成私有只读ISO，必须指定官方InfVerif缓存和全新输出目录；不安装驱动。原生验证并非宿主脚本自动执行，需在隔离Windows会话运行介质`go.cmd`并记录实际控制台结果。r1/r2命令和输入摘要已保留；不要重跑同一RAM目录以覆盖日志。

`verify.py`只读检查当前源码、既有阶段证据、本阶段证据与原生观察范围。`seal.py`用于本阶段提交后的封存，不应对已封存阶段重复执行。全部构建证据、ZIP、微软缓存、虚拟盘和日志留在Git忽略目录，Git仅记录源码/脚本/报告；提交本身不代表完整驱动完成。
