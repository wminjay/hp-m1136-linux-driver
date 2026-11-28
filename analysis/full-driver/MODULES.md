# 驱动包静态模块清单

仅包含已取得的 2012 年驱动 CAB；用途分类是静态提示，不等于功能验证。

```json
{
  "pe_paths": 285,
  "unique_pe_sha256": 279,
  "code_groups": 71,
  "resource_only_paths": 0,
  "roles": {
    "print-ui-status-or-support": 14,
    "usb-or-ews-transport": 6,
    "scan": 20,
    "fax-family-not-m1136": 6,
    "shared-image-library": 23,
    "microsoft-framework-installer": 2
  },
  "note": "Code groups use basename, architecture, image base, imports and exact executable-section bytes; language resources may still differ."
}
```

| 模块 | 架构 | 用途提示 | 代码字节数 | 同代码文件数 | 描述 |
|---|---|---|---:|---:|---|
| `HPM1210LM.dll` | 0x14c | print-ui-status-or-support | 114688 | 1 | HP Printer Language Monitor |
| `HPM1210GC.dll` | 0x14c | print-ui-status-or-support | 643072 | 1 | Zenographics Color Management Module |
| `HPM1210PP.dll` | 0x14c | print-ui-status-or-support | 40960 | 1 | Intelligent MetaFile Print Processor |
| `HPM1210SD.DLL` | 0x14c | print-ui-status-or-support | 167936 | 1 | IMF Driver (User Mode) for Windows 2000, XP and Vista |
| `HPM1210SM.exe` | 0x14c | print-ui-status-or-support | 266240 | 1 | HP Printer Status Monitor |
| `HPM1210SMs.dll` | 0x14c | print-ui-status-or-support | 4096 | 37 |  |
| `HPM1210SU.DLL` | 0x14c | print-ui-status-or-support | 872448 | 1 | Static Library for Xerces-C Version 1.7.0 |
| `HPM1210GC.dll` | 0x8664 | print-ui-status-or-support | 825344 | 1 | Zenographics Color Management Module |
| `HPM1210LM.dll` | 0x8664 | print-ui-status-or-support | 324096 | 1 | HP Printer Language Monitor |
| `HPM1210PP.dll` | 0x8664 | print-ui-status-or-support | 47616 | 1 | Intelligent MetaFile Print Processor |
| `HPM1210SD.DLL` | 0x8664 | print-ui-status-or-support | 235520 | 1 | IMF Driver (User Mode) for Windows 2000, XP and Vista |
| `HPM1210SM.exe` | 0x8664 | print-ui-status-or-support | 388608 | 1 | HP Printer Status Monitor |
| `HPM1210SMs.dll` | 0x8664 | print-ui-status-or-support | 5120 | 37 |  |
| `HPM1210SU.DLL` | 0x8664 | print-ui-status-or-support | 1283072 | 1 | Static Library for Xerces-C Version 1.7.0 |
| `mvhlewsi.dll` | 0x14c | usb-or-ews-transport | 188928 | 1 | Marvell High Level EWS Interface DLL (32 bit) |
| `mvusbews.dll` | 0x14c | usb-or-ews-transport | 45056 | 1 | Marvell EWS Interface DLL |
| `mvusbews.sys` | 0x14c | usb-or-ews-transport | 8704 | 1 | USB EWS Device Driver |
| `mvhlewsi.dll` | 0x8664 | usb-or-ews-transport | 223744 | 1 | Marvell High Level EWS Interface DLL (64 bit) |
| `mvusbews.dll` | 0x8664 | usb-or-ews-transport | 54272 | 1 | Marvell EWS Interface DLL |
| `mvusbews.sys` | 0x8664 | usb-or-ews-transport | 11776 | 1 | USB EWS Device Driver |
| `HPImgFlt.dll` | 0x14c | scan | 19968 | 1 |  |
| `M1130.ds` | 0x14c | scan | 344064 | 37 | HP Scan Software Driver |
| `m1130wia.dll` | 0x14c | scan | 106496 | 1 | HP Scan Software Driver |
| `m1130wia2.dll` | 0x14c | scan | 49152 | 1 | WIA DRIVER |
| `M1210.ds` | 0x14c | scan | 344064 | 37 | HP Scan Software Driver |
| `m1210nwia.dll` | 0x14c | scan | 114688 | 1 | HP Scan Software Driver |
| `m1210nwia2.dll` | 0x14c | scan | 50688 | 1 | WIA DRIVER |
| `m1210wia.dll` | 0x14c | scan | 106496 | 1 | HP Scan Software Driver |
| `m1210wia2.dll` | 0x14c | scan | 49152 | 1 | WIA DRIVER |
| `HPImgFlt.dll` | 0x8664 | scan | 26112 | 1 |  |
| `M1130.ds` | 0x8664 | scan | 456704 | 35 | HP Scan Software Driver |
| `M1130.ds` | 0x8664 | scan | 456704 | 2 | HP Scan Software Driver |
| `m1130wia.dll` | 0x8664 | scan | 148992 | 1 | HP Scan Software Driver |
| `m1130wia2.dll` | 0x8664 | scan | 62464 | 1 | WIA DRIVER |
| `M1210.ds` | 0x8664 | scan | 456704 | 35 | HP Scan Software Driver |
| `M1210.ds` | 0x8664 | scan | 456704 | 2 | HP Scan Software Driver |
| `m1210nwia.dll` | 0x8664 | scan | 154624 | 1 | HP Scan Software Driver |
| `m1210nwia2.dll` | 0x8664 | scan | 62976 | 1 | WIA DRIVER |
| `m1210wia.dll` | 0x8664 | scan | 148992 | 1 | HP Scan Software Driver |
| `m1210wia2.dll` | 0x8664 | scan | 62464 | 1 | WIA DRIVER |
| `HPM1210FAX.sys` | 0x14c | fax-family-not-m1136 | 7168 | 1 | HP Fax Software Driver |
| `HPM1210FPSD.dll` | 0x14c | fax-family-not-m1136 | 184320 | 1 | IMF Driver (User Mode) for Windows 2000, XP and Vista |
| `HPM1210FPSU.dll` | 0x14c | fax-family-not-m1136 | 794624 | 1 | Static Library for Xerces-C Version 1.7.0 |
| `HPM1210FAX.sys` | 0x8664 | fax-family-not-m1136 | 10240 | 1 | HP Fax Software Driver |
| `HPM1210FPSD.dll` | 0x8664 | fax-family-not-m1136 | 243712 | 1 | IMF Driver (User Mode) for Windows 2000, XP and Vista |
| `HPM1210FPSU.dll` | 0x8664 | fax-family-not-m1136 | 1172480 | 1 | Static Library for Xerces-C Version 1.7.0 |
| `Lfbmp15u.dll` | 0x14c | shared-image-library | 15360 | 1 | BMP filter (Win32) |
| `Lfcmp15u.dll` | 0x14c | shared-image-library | 311296 | 1 | CMP filter (Win32) |
| `Lffax15u.dll` | 0x14c | shared-image-library | 45056 | 1 | FAX filter (Win32) |
| `Lftif15u.dll` | 0x14c | shared-image-library | 110592 | 1 | TIF filter (Win32) |
| `ltclr15u.dll` | 0x14c | shared-image-library | 176128 | 1 | Color conversion (Win32) |
| `LTCON15u.dll` | 0x14c | shared-image-library | 36864 | 1 | Container Library (Win32) |
| `ltcry15u.dll` | 0x14c | shared-image-library | 663552 | 1 | OpenSSL Encryption Dynamic Link Library |
| `LTDIS15u.dll` | 0x14c | shared-image-library | 221184 | 1 | Display kernel (Win32) |
| `Ltdlgfile15u.dll` | 0x14c | shared-image-library | 335872 | 1 | Common Dialogs (File) (Win32) |
| `Ltdlgkrn15u.dll` | 0x14c | shared-image-library | 28672 | 1 | Common Dialogs (Kernel) (Win32) |
| `ltefx15u.dll` | 0x14c | shared-image-library | 221184 | 1 | Special effects (Win32) |
| `ltfil15u.dll` | 0x14c | shared-image-library | 106496 | 1 | Filter kernel (Win32) |
| `ltimgclr15u.dll` | 0x14c | shared-image-library | 180224 | 1 | Image processing (Color) (Win32) |
| `ltimgcor15u.dll` | 0x14c | shared-image-library | 270336 | 1 | Image processing (Core) (Win32) |
| `ltimgefx15u.dll` | 0x14c | shared-image-library | 184320 | 1 | Image processing (Effects) (Win32) |
| `ltimgopt15u.dll` | 0x14c | shared-image-library | 24064 | 1 | Image Optimizer (Win32) |
| `ltimgsfx15u.dll` | 0x14c | shared-image-library | 413696 | 1 | Image processing (Special Effects) (Win32) |
| `Ltimgutl15u.dll` | 0x14c | shared-image-library | 90112 | 1 | Image processing (Utilites) (Win32) |
| `ltkrn15u.dll` | 0x14c | shared-image-library | 389120 | 1 | Kernel (Win32) |
| `ltpdg15u.dll` | 0x14c | shared-image-library | 32768 | 1 | Paint Dialogs (Win32) |
| `ltpnt15u.dll` | 0x14c | shared-image-library | 73728 | 1 | Digital Paint Library (Win32) |
| `Lttwn15u.dll` | 0x14c | shared-image-library | 86016 | 1 | TWAIN Scanning Library (Win32) |
| `Ltwvc15u.dll` | 0x14c | shared-image-library | 679936 | 1 | Class Library Wrapper (Win32) |
| `WdfCoInstaller01009.dll` | 0x14c | microsoft-framework-installer | 58368 | 1 | WDF Coinstaller |
| `WdfCoInstaller01009.dll` | 0x8664 | microsoft-framework-installer | 63488 | 1 | WDF Coinstaller |

## 限制

- 同代码变体仅反编译一份；全部原文件及其版本/导入/导出记录保留在 inventory.json。
- shared-image-library 为第三方共享图像库；fax-family 项可能只用于 M1210 家族其他型号，不代表 M1136 有传真。
- 自动生成的代码、字符串与用途提示不能替代人工协议确认，也不能直接编译成可用 Linux 驱动。
