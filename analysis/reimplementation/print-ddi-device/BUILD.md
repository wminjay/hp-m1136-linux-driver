# 打印设备基础的重建与证据

本阶段添加生产设备 C 核心、Win32资源适配、共用的资源模型测试，以及原SD32指令观察工具。Git仅纳入源码、文档和经审查的合成 `original-01/cases.bin`/`validation.json`；原厂DLL、SDK/WDK缓存、VM、ISO、编译产物和实际设备数据不入库。

本机模型不依赖原厂DLL，可直接运行已纳入版本的合成夹具：

```sh
python3 analysis/reimplementation/print-ddi-device/validate_host.py --output /tmp/m1136-ddi-host-new
```

使用已有原厂32位SD及Python pefile/unicorn可重建参考，输出目录必须不存在：

```sh
.venv/bin/python analysis/reimplementation/print-ddi-device/generate.py --output /tmp/m1136-ddi-original-new
```

参考运行不是Windows原生测试。SDK布局工具需要本地19041 SDK的um/shared头文件目录 `sdk-headers` 和已有WDK的km/crt；不将这些文件混入发行包：

```sh
.venv/bin/python analysis/reimplementation/print-ddi-device/validate_abi.py --output /tmp/m1136-ddi-abi-new --clang /opt/homebrew/Cellar/llvm/20.1.2/bin/clang
```

Pi工具只传自己的源码及合成夹具，以普通用户在新临时目录编译运行并取回结果。当前实测为 `pi-03`，没有设备或服务调用：

```sh
python3 tools/validate_print_ddi_pi.py --output /tmp/m1136-ddi-pi-new --fixture analysis/reimplementation/print-ddi-device/original-01/cases.bin
```

Windows构建及隔离源码重建使用相同工具链参数，目录必须不存在：

```sh
python3 tools/build_print_ddi_win32.py --arch x64 --output /tmp/m1136-ddi-x64-new --clang /opt/homebrew/Cellar/llvm/20.1.2/bin/clang --dlltool /opt/homebrew/Cellar/llvm/20.1.2/bin/llvm-dlltool --linker /opt/homebrew/Cellar/lld/23.1.6/bin/lld-link --linker-library-path /opt/homebrew/Cellar/lld/23.1.6/lib:/opt/homebrew/Cellar/llvm/23.1.6/lib:/opt/homebrew/Cellar/z3/5.4.1/lib:/opt/homebrew/Cellar/xz/5.8.4/lib:/opt/homebrew/Cellar/lz4/1.11.1/lib
```

改为 `--arch x86` 和另一输出即可构建x86。`package.py` 接受上述四个工具参数及 `--output`，生成源码tar和干净目录内的双架构重建比较；本轮 `delivery-01` 已重建4个PE一致。包内README说明独立编译方式，主核心不依赖HP/Windows实现代码。

最终实际运行构建是 `x64-final-04`，介质是 `windows-04`。将合成cases.bin和自身DLL/EXE放在同一目录，运行EXE；`DDI_MODEL` 使用替身，`DDI_NATIVE` 才是系统资源部分。`registered_HDEV=0` 和 `hatch_readbacks=0` 必须保留。当前六项DLL没有可安装INF，不能作为完整驱动注册。旧01/02/03介质分别属于其源码快照，不用当前源码覆盖重建旧结果。

`make_media.py` 的01…04各只允许创建一次。go.cmd仅写 `X:\m1136-print-ddi-XX` 的RAM日志，该目录存在则退出90。新运行应扩展新修订，保留旧目录。人工屏幕转录及尚未通过的原生像素读回见REPORT。

```sh
.venv/bin/python analysis/reimplementation/print-ddi-device/audit.py --preflight
```

提交实现后运行 `--seal` 建立本地输入/证据封存；无参数复核。SDK头缓存和临时解包源码目录不进入封存证据清单，所需公开winddi摘要与源码包自身摘要另行核验。历史封存保持原样，当前总目标不关闭。
