# AirSane lineart7 隔离验收

使用已构建的 lineart7 `airsaned`。本夹具对应提交 `c219f3e`，原 AirSane v0.4.16 归档的 SHA-256 为 `0cc662c39978daefa8cfcaa6627054afcb17de166614a0119be4230ad10f1f86`，`exact-document-v0.4.16.patch` 的 SHA-256 为 `f1ec9546626c19594639b8667e02dcd66fc35eb4606990ff0d4e6244834c79b8`。用原构建窗口记录的候选程序摘要作为输入。两份夹具源文件置于同一目录。[严格图像补丁](../exact-document-v0.4.16.patch) · [构建与验收记录](../REPORT.md#平板图像核对后再发送-nextdocument)

在 Linux 上以普通用户运行，需要 Python 3.11 或更高版本、C 编译器及 SANE 开发头文件。将变量设为已构建的程序、其摘要和夹具源目录。

```sh
scratch=$(mktemp -d /var/tmp/m1136-lineart7-smoke.XXXXXX)
python3 -u "$fixture/run.py" "$candidate" "$digest" "$scratch/evidence"
```

只编译夹具 C 文件。候选进程使用独立的 SANE 配置，唯一后端为 `m1136smoke`，仅通过新目录里的 Unix socket 提供 HTTP。关闭 Bonjour、网络热插拔和 Web 界面。脚本仅终止它启动的子进程。候选和原构建树保留。[夹具后端](fixture.c) · [验收器](run.py)

成功要求缺整行、缺部分行、多整行、多部分行和零进展均返回空的 HTTP 503，状态为 `Aborted/0`。RGB 与一位线稿 PNG 核对 CRC、所有可见像素和 Content-Length，状态为 `Completed/1`，重复取图返回 404。模拟延迟要求一个或多个 HTTP 102 后返回完整图像。证据目录保留候选日志、能力 XML 与三份合成 PNG。

## 整幅彩色文档

`full-size.py` 以实际 M1136 SANE 源码编译整幅候选，临时修改其工作进程路径以输入 5100 × 7014 的合成 RGB。它验证 eSCL 的显式 600 dpi 选区到 SANE 工作进程参数，使用 curl 将响应存盘，再用 libpng 分行解码并比对全部源像素的 SHA-256。响应必须有准确的 Content-Length，只有一页可取。本测试另需 curl、pkg-config 和 libpng 开发头文件。输出含完整合成 PNG 和 HTTP 响应头。

```sh
scratch=$(mktemp -d /var/tmp/m1136-full-escl.XXXXXX)
python3 -u "$fixture/full-size.py" "$candidate" "$digest" \
  driver_reimplementation/native/sane_m1136.c "$scratch/evidence"
```

## 验证已打包的 SANE 模块

预构建模式使用相同的整幅高熵图和独立 PNG 解码器，直接载入已提取的 `libsane-m1136.so.1`。模块和 AirSane 程序均用已知 SHA-256 固定。此模式适用于候选的整幅 600 dpi 驱动包和 lineart9 AirSane，模块架构需要与隔离环境相符。

先为隔离运行环境生成夹具工作进程。命令里的夹具绝对路径、Python 解释器路径和证据目录要和随后运行时一致。`$output` 应指向尚未创建的证据目录。

```sh
python3 "$fixture/full-size.py" --make-worker "$stage/synthetic-worker" "$output/worker.json"
```

在无外部网络和 USB 设备的容器内，或在新建的私有挂载和网络命名空间内，把合成脚本以只读方式挂载到驱动编译时指定的 `/usr/bin/m1136-sane-capture-worker`。运行用户需要读取和执行该脚本的权限。`/dev/bus/usb` 必须不存在，或由一个空挂载目录遮蔽。所有挂载都在隔离环境内进行。然后运行：

```sh
python3 -u "$fixture/full-size.py" "$candidate" "$digest" \
    "$sane_library" "$output" --sane-library-sha256 "$sane_digest"
```

夹具在启动 AirSane 前校验固定工作进程路径及其访问方式，逐字节比较合成脚本，并校验已复制到独立 SANE 配置中的模块摘要。启动后从子进程的 Linux `/proc/<pid>/maps` 确认加载的是该模块，再发送扫描请求。输出 JSON 另附 AirSane、SANE 模块和合成工作进程的 SHA-256。源码模式原有的调用方式继续可用。

Bookworm ARM64 的隔离容器验证了两个运行模式。预构建模式使用按生产编译参数构建的 AArch64 模块，保留驱动的固定工作进程路径。两个模式都返回一页 5100 × 7014 PNG，响应体为 107,517,133 字节，SHA-256 为 `4238f114d2fb17557fa4695db4176cabba200758754f7b2428f6bfc46a25cc1f`，解码后的全部 107,314,200 个字节与合成像素一致。缺少固定工作进程、可写挂载、脚本内容错误、模块摘要错误和未挂载的空 USB 目录均在扫描前被拒绝。这次容器验收使用本地 AArch64 模块，实际 ARMv6 包需要在独立的 ARMv6 环境验证。
