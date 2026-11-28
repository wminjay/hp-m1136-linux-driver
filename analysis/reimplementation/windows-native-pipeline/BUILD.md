# 原生测试构建与交付

`tools/build_twain_native_pipeline_lab.py`以Clang20.1.2、llvm-dlltool20.1.2及lld-link23.1.6交叉构建，`-O2 -Wall -Wextra -Werror`，显式x86/x64架构、ASLR/NX及可重现链接。`build-r4-x86`、`build-r4-x64`是最终输入；只在WinPE x64实际执行了r4的x64客户端与其相邻DS/测试DSM。

| 最终文件 | x86字节 / SHA-256 | x64字节 / SHA-256 |
|---|---|---|
| 测试DS | 233984 / `8111a719c58cdeae37d528983b0e9ff4599c9896605cad7c6cb0a2d7a058fed5` | 281088 / `0091c9cda0903d3d62ed0b76ce76d14f40805ba73a411387b528ad1939688338` |
| 客户端 | 21504 / `fef7a27d4425d69b7087325e4cdc14d32473b3be68ea75e2083fb59c61a3530e` | 24576 / `9edf2a2b4332a449748ef53dbe57b5f67d6d68a4282bb764694b0af6451a7710` |
| 测试DSM | 2560 / `fa0fd2bc81b1411f8d566183727d55c91dd00f4835e0120977c9e94eab4a507f` | 2048 / `66de0da2b3fd13a549f6a500d98c053a1a0cdbd8d879e2c2ef463d7cdc568802` |

`make_media.py`生成只读ISO及新的X盘运行目录，不安装任何组件。每轮失败、构建和载荷独立保留。最终`pipeline-r4.iso`为921600字节，SHA-256 `4b09c32f7c0eecc03eef510e5ee3df79bfbcbde51e9654d17a3bf57915c44ec0`。原生成功与限制见[REPORT.md](REPORT.md)，不能把交叉编译收据中的`pe_executions=0`改写为构建器执行了Windows代码。

`delivery.py`已从173项纯源码交付独立解包、使用相同工具并行重建两架构的全部六个PE，逐字节与最终r4构建一致。未从主树复制任何OBJ/LIB/EXE/DLL/DS来替代重建，没有微软工具或系统二进制进入源码包。

源码包：`delivery-01/m1136-native-pipeline-source.zip`，299833字节，SHA-256 `7c76327c1ebe20fd69c94273ab456465ec7d681de473983b3bba4a06055edbc9`。构建/交付产物均是测试专用；不要注册测试DS或将测试TWAIN_32.DLL放进系统目录。

`audit.py --preflight`检查当前输入、既有封存、原生转录范围、构建/交付摘要和PE导入；提交后`--seal`仅为本次新阶段生成一次封存。之后无参数运行只读复核。原厂文件、镜像、日志和二进制继续留在Git忽略目录，本地Git记录测试源码、脚本和报告。本轮生产文件未变，没有新增Pi运行或主机生产C回归结果。
