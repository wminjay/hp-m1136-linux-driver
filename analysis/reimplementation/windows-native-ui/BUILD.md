# Windows 合成图像界面测试包

这是测试夹具，不是可安装驱动。两个位数各有独立的客户端和LAB数据源，不能混用。生产核心/设置/渲染代码未改变。真实USB、生产异步线程和DSM加载器不在本测试范围内。

## 构建

在项目根目录执行，下列工具路径按本机安装调整；输出目录必须尚不存在。

```sh
python3 tools/build_twain_native_ui_lab.py --arch x64 --output /absolute/new-build-dir --clang /absolute/clang --dlltool /absolute/llvm-dlltool --linker /absolute/lld-link
```

macOS上的lld如需动态库搜索路径，可传`--linker-library-path`。x86将`--arch`改为`x86`。编译使用C11、O2、警告视为错误、freestanding且不链接CRT；只链接系统导入库。`build-result.json`记录复制源码、命令、产物哈希；构建本身不运行PE。

## 原生执行步骤（尚未执行）

在已登录的Windows 10测试桌面中解压运行包，进入`x86`或`x64`目录，使用普通权限命令提示符运行：

```bat
m1136_native_ui_test.exe > result.txt 2>&1
echo %ERRORLEVEL%
```

客户端拒绝Session 0或不可见window station。无需安装/注册/管理员权限/连接打印机。每个位数规划12个流程（4格式×3传输）、每流程3张300×300合成图：实际设置窗口、预览绘制回调、INFO重复查询、无效MEMORY、完整像素核对、队列及卸载检查。预览向客户端创建的内存位图绘制，仅读取该位图中心像素；不读取桌面或用户窗口像素。此项不证明系统自动触发的绘制时序。

FILE流程只在ASCII TEMP路径下新建专用唯一目录并检查合成BMP；成功后删除自建文件/目录。路径冲突或非ASCII TEMP会明确失败，不覆盖现有目录。失败时可能留下该合成文件夹供排查。客户端动态加载同目录固定名称的LAB数据源；不要用原厂或其他DLL替换。

返回0且输出`result:passed`才表示该位数本次原生运行成功。保留日志、系统/位数及产物SHA256。交叉编译成功、PE审计和源码重建一致均不能替代原生执行。
