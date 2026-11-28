# 原厂 x64 纯编码对照工具

本工具需要本地已有、摘要匹配的官方原 GC；它不包含原厂二进制，也不是可安装的生产驱动包。先在新的输出目录构建：

```sh
python3 tools/build_print_jbig_reference_lab.py \
  --output analysis/reimplementation/print-jbig-native-reference/probe-build-new \
  --clang /opt/homebrew/Cellar/llvm/20.1.2/bin/clang \
  --dlltool /opt/homebrew/Cellar/llvm/20.1.2/bin/llvm-dlltool \
  --linker /opt/homebrew/Cellar/lld/23.1.6/bin/lld-link \
  --linker-library-path /opt/homebrew/Cellar/lld/23.1.6/lib:/opt/homebrew/Cellar/llvm/23.1.6/lib:/opt/homebrew/Cellar/z3/5.4.1/lib:/opt/homebrew/Cellar/xz/5.8.4/lib:/opt/homebrew/Cellar/lz4/1.11.1/lib
```

实际执行的r3 EXE为25,088字节，SHA-256 `3d8cd2e9de10f88266805d646510de5590ebf0d2e6ef569b24066205664cac7f`。独立目录重建必须得到相同PE。客户端只支持这份固定版本的x64 DLL，内部只读CRT偏移不可用于其他版本。

```sh
python3 analysis/reimplementation/print-jbig-native-reference/candidate_vectors.py \
  --output analysis/reimplementation/print-jbig-native-reference/candidates-new
```

此命令使用本地已有公开JBIG源码及前阶段已披露的保护补丁，独立解码与Windows探针完全相同的22幅候选。它不调用原厂DLL。

`make_media.py --build <构建目录> --revision r3` 生成私有只读ISO；新输出目录不得已经存在。r1/r2是历史失败尝试，当前生成器只生成r3格式，不重建或覆盖它们。ISO含原厂DLL，仅供本地对照，不入Git或源码发行包。

在本阶段已使用的新隔离WinPE中运行光盘的 `go.cmd`。它只创建专用 `X:\m1136-jbig-original-r3` RAM目录，并逐次设置环境变量 `M1136_REF_CASE=0…21` 启动客户端，输出 `case-00.txt…case-21.txt` 和退出汇总。目录已存在时退出90，不重复覆盖。原DLL通过标准加载器直接加载，不替换System32文件、不安装驱动。

每项退出0表示字节及回调一致，2表示差异，1/90表示客户端错误；r1/r2的255单列为未定位的原生退出。查看逐项日志后关闭自建窗口、恢复原ISO。本阶段实际的7一致/15差异是调查结果，不能把退出2标为兼容通过。

本机阶段审计：

```sh
.venv/bin/python analysis/reimplementation/print-jbig-native-reference/audit.py --preflight
```

提交后使用 `--seal` 建立一次本地哈希封存，之后无参数核对。历史阶段不修改；本阶段审计只验证此前封存证据，并按新基线明确列出本轮改变的工作文档。
