# 有限多页待传队列阶段源码

整个驱动仍未完成。当前核心支持采集完成后发布有限页批次、每页独立色表、MEMORY/NATIVE/FILE逐页传输、剩余队列保留及批次清理。当前实体采集仍为一张平板页；活跃接收、多图界面、每图编辑、原异常状态分支及Windows/实扫等仍开放。

需要Python3、Pillow、C11编译器和pthread；内存检查测试还需要ASan/UBSan。解压后可运行：

```sh
python3 -m unittest -v test_twain_pending test_twain_settings_ui
```

包内包含当前测试所需的合成原消费者观察JSON，不含原商业驱动或真实扫描数据。原参考再生成需要原工作区材料，不能用仅有源码包的测试替代全部原驱动对照。

完整128方法隔离测试和18个PE逐字节重建的命令见外部交付记录。Windows交叉构建需要显式指定LLVM clang、llvm-dlltool及lld-link路径；参数见`tools/build_capture_win32.py --help`。包内无预编译PE，交叉构建和CPU/ABI检查不代表Windows/DSM/GDI原生运行。

附加页槽由调用方持有，容量1..65534；所有权通过成功追加转移，批次像素共享64MiB预算。失败追加仍归生产者，释放失败保留失败页与未访问页并禁止重试。该有界资源策略、RESET立即清理及普通状态检查仍不能算完整原SDK/异常ABI等价。

这是完整项目的阶段源码包。许可见各文件和COPYING；原动态分配器、完整SDK/WIA/内核/打印模式/安装卸载回滚及恢复等交付范围以GOAL.md为准。
