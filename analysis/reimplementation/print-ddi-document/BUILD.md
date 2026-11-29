# 重建文档 DDI 及对照

生产核心为 `print_ddi.c` 加 `print_document.c`，私有服务由 `print_ddi_win32.c` 提供。Git纳入源码、报告和经审查的合成文档夹具，不包含原厂DLL、构建目录、ISO、VM或真实图像。

有本地原SD32/GC32及Python pefile/unicorn时，可在新目录重跑原指令：

```sh
.venv/bin/python analysis/reimplementation/print-ddi-document/generate.py --output /tmp/m1136-document-original-new
.venv/bin/python analysis/reimplementation/print-ddi-document/validate.py --output /tmp/m1136-document-host-new
.venv/bin/python analysis/reimplementation/print-ddi-document/validate_abi.py --output /tmp/m1136-document-abi-new --clang /opt/homebrew/Cellar/llvm/20.1.2/bin/clang
python3 tools/validate_print_document_pi.py --output /tmp/m1136-document-pi-new --fixture analysis/reimplementation/print-ddi-document/original-01/cases.bin
```

本机和Pi模型使用已纳入Git的合成设备/文档夹具，不执行原厂代码。原指令生成器另用旧阶段已固定的合成DEVMODE生成函数；SDK布局工具另需旧阶段本地SDK/WDK头目录。Pi工具只传自己的C源码和两份合成夹具，无设备访问。

Windows构建（x86另选新目录并更改arch）：

```sh
python3 tools/build_print_ddi_win32.py --arch x64 --output /tmp/m1136-document-x64-new --clang /opt/homebrew/Cellar/llvm/20.1.2/bin/clang --dlltool /opt/homebrew/Cellar/llvm/20.1.2/bin/llvm-dlltool --linker /opt/homebrew/Cellar/lld/23.1.6/bin/lld-link --linker-library-path /opt/homebrew/Cellar/lld/23.1.6/lib:/opt/homebrew/Cellar/llvm/23.1.6/lib:/opt/homebrew/Cellar/z3/5.4.1/lib:/opt/homebrew/Cellar/xz/5.8.4/lib:/opt/homebrew/Cellar/lz4/1.11.1/lib
```

`package.py`接受上述output和四项工具参数，生成源码tar与隔离双架构重建；包内README说明独立编译模型。重建比较执行过的PE字节，同时记录当前精确源码摘要。源码包不携带HP依赖；DLL的GC.WritePrinter导入没有替代实现。

本轮WinPE为 `windows-01`，仅生成一次。`make_media.py --build`准备私有只读ISO，包括自身两PE、两份合成夹具和已有原GC64依赖；不是可分享的纯源码包。Windows客户端的 `DOC_MODEL` 使用假输出，`DDI_NATIVE` 只测设备资源；两者不能互换解释。`go.cmd`只写 `X:\m1136-print-document-01` RAM目录，该目录存在即拒绝重复运行。不要覆盖旧媒体或RAM目录，后续运行应建立新修订。

当前正式结果为 `host-final`、`pi-final`、`abi-02` 和 `delivery-02`。`x64-final` 是WinPE执行对应快照，源码包内当前源码的重建PE与它相同。早期失败目录保留。

```sh
.venv/bin/python analysis/reimplementation/print-ddi-document/audit.py --preflight
```

提交后使用 `--seal`建立一次本地封存，无参数复核。审计核对基线、旧阶段证据、明确的源码变更及before副本，保留未通过的原生像素、真实输出和完整驱动门槛。
