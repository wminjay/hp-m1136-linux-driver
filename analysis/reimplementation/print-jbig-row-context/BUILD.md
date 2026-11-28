# 可重建的原生调用保护与上下文调查

本阶段需要本地已有原GC64及已披露边界修正的JBIG-KIT参考源码。原厂DLL只放入私有只读ISO，不包含在Git或源码发行中。使用新的输出目录：

```sh
python3 analysis/reimplementation/print-jbig-row-context/candidate_vectors.py \
  --output analysis/reimplementation/print-jbig-row-context/candidates-new
.venv/bin/python analysis/reimplementation/print-jbig-row-context/investigate.py \
  --output analysis/reimplementation/print-jbig-row-context/original-new \
  --candidates analysis/reimplementation/print-jbig-row-context/candidates-new
.venv/bin/python analysis/reimplementation/print-jbig-row-context/diagnose_boundaries.py \
  --output analysis/reimplementation/print-jbig-row-context/boundaries-new
```

候选26项都必须解码还原；原流调查保留失败解码和寄存器破坏，不能把脚本成功运行理解为原流全部正确。诊断的CD/00是显式合成分配初值，不是Windows真实堆内容。前阶段22个确定性输入保留，22/23/24分别取旧6/7/8只清除首像素，25取旧9作同样改动。

```sh
python3 tools/build_print_jbig_reference_lab.py \
  --output analysis/reimplementation/print-jbig-row-context/probe-new \
  --clang /opt/homebrew/Cellar/llvm/20.1.2/bin/clang \
  --dlltool /opt/homebrew/Cellar/llvm/20.1.2/bin/llvm-dlltool \
  --linker /opt/homebrew/Cellar/lld/23.1.6/bin/lld-link \
  --linker-library-path /opt/homebrew/Cellar/lld/23.1.6/lib:/opt/homebrew/Cellar/llvm/23.1.6/lib:/opt/homebrew/Cellar/z3/5.4.1/lib:/opt/homebrew/Cellar/xz/5.8.4/lib:/opt/homebrew/Cellar/lz4/1.11.1/lib
```

本轮构建新增带展开信息的 `ref_call` 汇编保护及已有 `print_sha256.h`。得到的PE应与实际执行的 `probe-01` 相同。当前客户端需要 `M1136_REF_CASE=0…25` 和64字符的 `M1136_REF_HASH`；旧阶段介质属于其原基线提交，不用当前客户端覆盖重建。

```sh
python3 analysis/reimplementation/print-jbig-row-context/make_media.py \
  --build analysis/reimplementation/print-jbig-row-context/probe-new \
  --reference analysis/reimplementation/print-jbig-row-context/original-new
```

生成器只创建一次 `native-01`，已存在则拒绝覆盖。在已用的新隔离WinPE中运行光盘 `go.cmd`；只写 `X:\m1136-jbig-context-01` 的RAM日志，已存在则退出90。每行 `REF` 的 `n/d/e/b/h` 分别为原流长度、候选字节相同、回调相同、RBX改写次数、与重建流摘要相同。退出0表示字节/回调相同，2表示比较差异，1/90表示客户端错误。`h=1`仅证明流摘要对应，不等同于解码正确。结束后检查runtime中的实际退出码，再关闭自建窗口并恢复原ISO。

```sh
.venv/bin/python analysis/reimplementation/print-jbig-row-context/audit.py --preflight
```

提交后 `--seal` 建立一次本地封存，无参数复核。审计保留所有旧阶段文件并核对新基线的明确改动；不把15个旧差异删成只剩通过项。
