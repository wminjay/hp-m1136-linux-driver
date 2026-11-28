# 构建、交付与证据核验

最终测试构建为`build-r2-x86`、`build-r2-x64`。使用Clang20.1.2、llvm-dlltool20.1.2、lld-link23.1.6，开启严格警告、优化及ASLR/NX；没有关闭Windows安全校验。`tools/build_twain_native_pipeline_lab.py --real-dsm-client`只生成项目测试DS和官方DSM客户端，不生成或伪造DSM。默认模式仍生成此前通知替身测试包。

| 文件 | x86字节 / SHA-256 | x64字节 / SHA-256 |
|---|---|---|
| 测试DS | 233984 / `f0a39ee037cb02382301f4105b9122935671ca5c50acc4c485ab53a39bba4dad` | 281088 / `b013589a4f8ea93d09f8d0250ec3674cc4c4629c65c14f351f8f2ad253ac15ac` |
| 官方DSM客户端 | 24064 / `7294e6535017ad58edc9e8496ff5055dd8b7e7545c59606695cc983d4178cf78` | 26624 / `7325a3df8d2c75566089d98e1e493ab5478bbdf9555b1e1202813c1a2f5385ae` |
| 生产bound DS | 230400 / `3e0b211815edd4f0ca66113345bc83f0b7b4de6018b76c8380e3e21c137da652` | 277504 / `895413d470a0803385c8a5c58e3c81d13776543942b5774c51221f264c613e8d` |
| 生产unbound DS | 53248 / `6475951ddd8384c046d4b5b7d0a7868e6444f85f59d196d94658c8f422656984` | 64000 / `78ff0d16a3e0b747927c11b2147d541dda25e25decfeae2602eeead63ee0c78f` |

仅测试DS/客户端与原包官方DSM在WinPE x64执行。生产bound DS含真实USB后端，本轮只构建，没有执行；unbound DS同样没有原生执行。x86均未原生执行。不能把实验室路径成功写成真实USB或全部发行物已验收。

`delivery.py`已将180项纯源码独立解包，重建上述八个PE，全部逐字节一致，并在独立源码树执行3项事件测试。源码包`delivery-01/m1136-real-dsm-source.zip`为316952字节，SHA-256 `33659838b1c5a0cb7a3981333c64a7863d1592a52293bcba7492f31fa84daa92`。排除官方DSM/微软/HP二进制、OBJ/LIB和凭据。源码交付不包含官方参考源码。

`make_media.py`把项目测试构建和官方DSM原包成员放入本地忽略的私有ISO，附官方许可。r1/r2使用不同RAM目录和发现子目录；精确暂存源文件移到同轮日志目录保留后，仅移除空的同轮目录。官方缓存、ISO及guest日志不进入Git或源码包。最终ISO SHA-256为`804294f8bc615871836b2ccd02dac42928872932440f1d85ed0fdfbce87e91e9`。

原生失败/成功范围与转录限制见[REPORT.md](REPORT.md)。`audit.py --preflight`核验输入；提交后`--seal`仅封存本次新阶段；无参数只读复核。主机优化/检测和独立源码回归通过，未新增Pi测试。整个驱动、签名和安装回滚未完成。
