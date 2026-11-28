# 扫描流整页接收阶段源码

整个驱动仍未完成。当前原生采集核心支持页/纸循环、0x18 NewPage、EndSheet隐式NewPage及整页交付回调。回调可在EndJob之前复制已完成的页；TWAIN采集适配器已接入新状态机并保留取消/释放命令之间的未消费USB数据。其实体采集仍使用单页存储，TWAIN工作线程的活跃多图发布、完整多图界面及每图编辑继续开放。

需要Python3、Pillow和C11编译器；检测构建需要ASan/UBSan，线程测试需要pthread。解压后运行：

```sh
python3 -m unittest -v test_scanner_stream test_scanner_acquire test_scanner_acquire_reference
```

新流核心比较36份原扫描循环参考的事件顺序和页数据；transport、SDK receiver及WinSock字节序是原参考的替身。私有ac_receiver回调有独立的借用/取消/错误语义，不是原SDK回调ABI。C核心只接收明确配置的Gray8和逐行BRG8并发布紧排Gray8/RGB24，没有发现或新增硬件ADF能力。

接收器自行设定页数、帧数和64位总线字节预算。交付失败或超出页数时请求取消，并在已知CANCEL/ABORT及RELEASE回复后返回对应结果；超时或通信未知保留未结算事实。页缓冲在下一StartPage复用，持有结果必须在回调返回前复制。完整帧/行预算、原异常恢复、空图与SDK资源行为仍不能据此声称等价。

完整135方法隔离测试及18个PE逐字节重建见外部交付记录。Windows交叉构建参数见`tools/build_capture_win32.py --help`，须显式提供LLVM工具路径。包内无预编译PE、原商业驱动或真实扫描数据。实际Windows/DSM/GDI、实扫、WIA/内核/打印剩余模式、安装卸载和回滚及GOAL.md全范围仍开放；这不是整个驱动的完整发行包。
