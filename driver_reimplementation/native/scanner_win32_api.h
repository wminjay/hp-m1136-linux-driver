/* SPDX-License-Identifier: GPL-2.0-or-later
 * Minimal independent Win32 declarations used by the scanner transport.
 */
#ifndef M1136_SCANNER_WIN32_API_H
#define M1136_SCANNER_WIN32_API_H
#include <stddef.h>
#include <stdint.h>
#if defined(SW_TEST_API)
#define SW_IMPORT
#define SW_CALL
#elif defined(_WIN32) && (defined(_M_IX86) || defined(_M_X64))
#define SW_IMPORT __declspec(dllimport)
#define SW_CALL __stdcall
#else
#error "Windows x86/x64 or synthetic API tests required"
#endif
struct sw_guid { uint32_t a; uint16_t b,c; unsigned char d[8]; };
struct sw_interface { uint32_t size; struct sw_guid guid; uint32_t flags; uintptr_t reserved; };
struct sw_overlapped { uintptr_t internal,internal_high; uint32_t offset,offset_high; void *event; };
struct sw_security_attributes { uint32_t length; void *descriptor; int inherit; };
SW_IMPORT void *SW_CALL GetProcessHeap(void);
SW_IMPORT void *SW_CALL HeapAlloc(void *,uint32_t,size_t);
SW_IMPORT int SW_CALL HeapFree(void *,uint32_t,void *);
SW_IMPORT uint32_t SW_CALL GetLastError(void);
SW_IMPORT void SW_CALL SetLastError(uint32_t);
SW_IMPORT void *SW_CALL LocalFree(void *);
SW_IMPORT int SW_CALL ConvertStringSecurityDescriptorToSecurityDescriptorW(const uint16_t *,uint32_t,void **,uint32_t *);
SW_IMPORT void *SW_CALL CreateMutexExW(struct sw_security_attributes *,const uint16_t *,uint32_t,uint32_t);
SW_IMPORT uint32_t SW_CALL GetCurrentThreadId(void);
SW_IMPORT int SW_CALL GetModuleHandleExW(uint32_t,const uint16_t *,void **);
SW_IMPORT int SW_CALL FreeLibrary(void *);
SW_IMPORT void *SW_CALL CreateFileW(const uint16_t *,uint32_t,uint32_t,void *,uint32_t,uint32_t,void *);
SW_IMPORT void *SW_CALL CreateEventW(void *,int,int,const uint16_t *);
SW_IMPORT int SW_CALL ResetEvent(void *);
SW_IMPORT int SW_CALL SetEvent(void *);
SW_IMPORT void *SW_CALL CreateThread(void *,size_t,uint32_t (SW_CALL *)(void *),void *,uint32_t,uint32_t *);
SW_IMPORT int SW_CALL CloseHandle(void *);
SW_IMPORT int SW_CALL ReadFile(void *,void *,uint32_t,uint32_t *,struct sw_overlapped *);
SW_IMPORT int SW_CALL WriteFile(void *,const void *,uint32_t,uint32_t *,struct sw_overlapped *);
SW_IMPORT int SW_CALL DeviceIoControl(void *,uint32_t,void *,uint32_t,void *,uint32_t,uint32_t *,struct sw_overlapped *);
SW_IMPORT uint32_t SW_CALL WaitForSingleObject(void *,uint32_t);
SW_IMPORT int SW_CALL GetOverlappedResult(void *,struct sw_overlapped *,uint32_t *,int);
SW_IMPORT int SW_CALL CancelIo(void *);
SW_IMPORT void *SW_CALL SetupDiGetClassDevsW(const struct sw_guid *,const uint16_t *,void *,uint32_t);
SW_IMPORT int SW_CALL SetupDiEnumDeviceInterfaces(void *,void *,const struct sw_guid *,uint32_t,struct sw_interface *);
SW_IMPORT int SW_CALL SetupDiGetDeviceInterfaceDetailW(void *,struct sw_interface *,void *,uint32_t,uint32_t *,void *);
SW_IMPORT int SW_CALL SetupDiDestroyDeviceInfoList(void *);
#if !defined(SW_TEST_API)
_Static_assert(sizeof(struct sw_overlapped)==(sizeof(void *)==4?20:32),"Windows OVERLAPPED ABI");
_Static_assert(sizeof(struct sw_interface)==(sizeof(void *)==4?28:32),"Windows interface data ABI");
_Static_assert(offsetof(struct sw_overlapped,event)==(sizeof(void *)==4?16:24),"Windows event offset");
#endif
#endif
