/* SPDX-License-Identifier: MIT
 * Independent EWS USB function driver candidate. Not production validated.
 * Uses the operating system's KMDF, never the vendor's driver code.
 */
#include <ntddk.h>
#include <usb.h>
#include <wdf.h>
#include <wdfusb.h>

#define EWS_GET_TIMEOUT 0x22600cUL
#define EWS_SET_TIMEOUT 0x22a008UL
#define EWS_RESET_PORT 0x22a014UL
#define EWS_CONFIGURATION 0x226018UL
#define EWS_RESET_PIPE 0x22a01cUL
#define EWS_DEVICE_DESCRIPTOR 0x226020UL
#define EWS_STRING 0x226024UL
#define EWS_ABORT_PIPE 0x22a028UL
#define EWS_WAIT_INTERRUPT 0x226404UL
#define EWS_REGISTER_EVENT 0x226408UL
#define EWS_UNREGISTER_EVENT 0x22640cUL
#define EWS_MAX_TRANSFER 65536UL
#define EWS_MAX_WAITERS 64L
#define EWS_POOL_TAG 'swEN'
#if NTDDI_VERSION >= NTDDI_WIN8
#define EWS_NONPAGED_POOL NonPagedPoolNx
#else
/* Windows 7 has no NX nonpaged pool type. Never pass its newer enum value. */
#define EWS_NONPAGED_POOL NonPagedPool
#endif

#if defined(__clang__) && defined(_AMD64_) && defined(EWS_CLANG_LEGACY_IRQL)
/* WDK 19041 inlines the MSVC __readcr8 intrinsic. Clang 20 needs its
 * equivalent kernel instruction explicitly; this is never user-mode code. */
static __forceinline KIRQL EwsCurrentIrql(void) {
  ULONG64 value;
  __asm__ volatile("mov %%cr8, %0" : "=r"(value));
  return (KIRQL)value;
}
#else
#define EwsCurrentIrql KeGetCurrentIrql
#endif

static const GUID ews_interface = {
    0x4cf4b43d,
    0x4834,
    0x4595,
    {0x9d, 0x59, 0x9f, 0x1f, 0xeb, 0x68, 0xb4, 0xd1}};
static const GUID ews_notification = {
    0x2d0de090,
    0xc0c8,
    0x4ebe,
    {0xa8, 0xb4, 0xa3, 0xc9, 0xe4, 0xcd, 0x9d, 0x82}};

typedef struct {
  WDFDEVICE device;
  WDFUSBDEVICE usb;
  WDFUSBPIPE pipes[3]; /* bulk IN, bulk OUT, interrupt IN */
  volatile LONG timeouts[3];
  WDFQUEUE wait_queue;
  WDFSPINLOCK event_lock;
  WDFWORKITEM maintenance_work;
  WDFREQUEST maintenance_request;
  ULONG maintenance_code, maintenance_selector;
  volatile LONG maintenance;
  PKEVENT event;
  WDFFILEOBJECT event_owner;
  volatile LONG waiters;
  volatile LONG ready;
  BOOLEAN interrupt_failed; /* protected by event_lock */
} EWS_DEVICE;
WDF_DECLARE_CONTEXT_TYPE_WITH_NAME(EWS_DEVICE, EwsDevice)
typedef struct {
  PKEVENT event;
  size_t length;
  BOOLEAN write;
} EWS_REQUEST;
WDF_DECLARE_CONTEXT_TYPE_WITH_NAME(EWS_REQUEST, EwsRequest)
typedef struct {
  BOOLEAN closing;
} EWS_FILE;
WDF_DECLARE_CONTEXT_TYPE_WITH_NAME(EWS_FILE, EwsFile)

DRIVER_INITIALIZE DriverEntry;
EVT_WDF_DRIVER_DEVICE_ADD EwsAdd;
EVT_WDF_DEVICE_PREPARE_HARDWARE EwsPrepare;
EVT_WDF_DEVICE_RELEASE_HARDWARE EwsRelease;
EVT_WDF_DEVICE_D0_ENTRY EwsD0Entry;
EVT_WDF_DEVICE_D0_EXIT EwsD0Exit;
EVT_WDF_DEVICE_FILE_CREATE EwsFileCreate;
EVT_WDF_FILE_CLEANUP EwsFileCleanup;
EVT_WDF_OBJECT_CONTEXT_CLEANUP EwsRequestCleanup;
EVT_WDF_IO_IN_CALLER_CONTEXT EwsCaller;
EVT_WDF_IO_QUEUE_IO_READ EwsRead;
EVT_WDF_IO_QUEUE_IO_WRITE EwsWrite;
EVT_WDF_IO_QUEUE_IO_DEVICE_CONTROL EwsControl;
EVT_WDF_IO_QUEUE_IO_STOP EwsStop;
EVT_WDF_IO_QUEUE_IO_STOP EwsControlStop;
EVT_WDF_WORKITEM EwsMaintenance;
EVT_WDF_IO_QUEUE_IO_CANCELED_ON_QUEUE EwsWaitCanceled;
EVT_WDF_REQUEST_COMPLETION_ROUTINE EwsTransferComplete;
EVT_WDF_USB_READER_COMPLETION_ROUTINE EwsInterrupt;
EVT_WDF_USB_READERS_FAILED EwsReaderFailed;

static void EwsSignal(EWS_DEVICE *d, WDFFILEOBJECT owner) {
  PKEVENT event = NULL;
  WdfSpinLockAcquire(d->event_lock);
  if (!owner || d->event_owner == owner) {
    event = d->event;
    d->event = NULL;
    d->event_owner = NULL;
  }
  WdfSpinLockRelease(d->event_lock);
  if (event) {
    KeSetEvent(event, IO_NO_INCREMENT, FALSE);
    ObDereferenceObject(event);
  }
}

VOID EwsRequestCleanup(WDFOBJECT object) {
  EWS_REQUEST *r = EwsRequest(object);
  if (r->event) {
    ObDereferenceObject(r->event);
    r->event = NULL;
  }
}

/* Resolve user handles before queue dispatch leaves the requestor's process. */
VOID EwsCaller(WDFDEVICE device, WDFREQUEST request) {
  WDF_REQUEST_PARAMETERS p;
  NTSTATUS status = STATUS_SUCCESS;
  WDF_REQUEST_PARAMETERS_INIT(&p);
  WdfRequestGetParameters(request, &p);
  if (p.Type == WdfRequestTypeDeviceControl &&
      p.Parameters.DeviceIoControl.IoControlCode == EWS_REGISTER_EVENT) {
    HANDLE handle = NULL;
    PVOID bytes = NULL;
    size_t n = sizeof(handle);
#ifdef _WIN64
    if (IoIs32bitProcess(WdfRequestWdmGetIrp(request)))
      n = sizeof(ULONG);
#endif
    status = EwsCurrentIrql() == PASSIVE_LEVEL
                 ? WdfRequestRetrieveInputBuffer(request, n, &bytes, NULL)
                 : STATUS_INVALID_DEVICE_REQUEST;
    if (NT_SUCCESS(status)) {
      if (n == sizeof(ULONG)) {
        ULONG value;
        RtlCopyMemory(&value, bytes, sizeof(value));
        handle = (HANDLE)(ULONG_PTR)value;
      } else
        RtlCopyMemory(&handle, bytes, sizeof(handle));
      status = ObReferenceObjectByHandle(
          handle, EVENT_MODIFY_STATE, *ExEventObjectType,
          WdfRequestGetRequestorMode(request),
          (PVOID *)&EwsRequest(request)->event, NULL);
    }
  }
  if (NT_SUCCESS(status))
    status = WdfDeviceEnqueueRequest(device, request);
  if (!NT_SUCCESS(status)) {
    EwsRequestCleanup(request);
    WdfRequestComplete(request, status);
  }
}

VOID EwsFileCreate(WDFDEVICE device, WDFREQUEST request, WDFFILEOBJECT file) {
  UNREFERENCED_PARAMETER(device);
  EwsFile(file)->closing = FALSE;
  WdfRequestComplete(request, STATUS_SUCCESS);
}

VOID EwsFileCleanup(WDFFILEOBJECT file) {
  EWS_DEVICE *d = EwsDevice(WdfFileObjectGetDevice(file));
  WdfSpinLockAcquire(d->event_lock);
  EwsFile(file)->closing = TRUE;
  WdfSpinLockRelease(d->event_lock);
  EwsSignal(d, file);
}

static void EwsDrain(EWS_DEVICE *d, NTSTATUS status) {
  WDFREQUEST request;
  for (unsigned i = 0; i < EWS_MAX_WAITERS; i++) {
    if (!NT_SUCCESS(WdfIoQueueRetrieveNextRequest(d->wait_queue, &request)))
      break;
    InterlockedDecrement(&d->waiters);
    WdfRequestComplete(request, status);
  }
}

VOID EwsWaitCanceled(WDFQUEUE queue, WDFREQUEST request) {
  EWS_DEVICE *d = EwsDevice(WdfIoQueueGetDevice(queue));
  InterlockedDecrement(&d->waiters);
  WdfRequestComplete(request, STATUS_CANCELLED);
}

VOID EwsInterrupt(WDFUSBPIPE pipe, WDFMEMORY memory, size_t length,
                  WDFCONTEXT context) {
  EWS_DEVICE *d = context;
  WDFREQUEST request;
  size_t available;
  PVOID bytes = WdfMemoryGetBuffer(memory, &available);
  UNREFERENCED_PARAMETER(pipe);
  if (length > available || length > EWS_MAX_TRANSFER)
    return;
  /* Bound work even if other CPUs continuously replenish the manual queue. */
  for (unsigned i = 0; i < EWS_MAX_WAITERS; i++) {
    if (!NT_SUCCESS(WdfIoQueueRetrieveNextRequest(d->wait_queue, &request)))
      break;
    PVOID output;
    size_t capacity;
    NTSTATUS status;
    InterlockedDecrement(&d->waiters);
    if (!length) {
      WdfRequestCompleteWithInformation(request, STATUS_SUCCESS, 0);
      continue;
    }
    status =
        WdfRequestRetrieveOutputBuffer(request, length, &output, &capacity);
    if (NT_SUCCESS(status)) {
      RtlCopyMemory(output, bytes, length);
      WdfRequestCompleteWithInformation(request, STATUS_SUCCESS, length);
    } else
      WdfRequestComplete(request, status);
  }
  /* PnP copies this nonpaged notification before returning. */
  size_t total = sizeof(TARGET_DEVICE_CUSTOM_NOTIFICATION) + length;
  if (total <= MAXUSHORT) {
    PTARGET_DEVICE_CUSTOM_NOTIFICATION n =
        ExAllocatePoolWithTag(EWS_NONPAGED_POOL, total, EWS_POOL_TAG);
    if (n) {
      RtlZeroMemory(n, total);
      n->Version = 1;
      n->Size = (USHORT)total;
      n->Event = ews_notification;
      n->NameBufferOffset = -1;
      RtlCopyMemory(n->CustomDataBuffer, bytes, length);
      IoReportTargetDeviceChangeAsynchronous(
          WdfDeviceWdmGetPhysicalDevice(d->device), n, NULL, NULL);
      ExFreePoolWithTag(n, EWS_POOL_TAG);
    }
  }
  EwsSignal(d, NULL);
}

BOOLEAN EwsReaderFailed(WDFUSBPIPE pipe, NTSTATUS status,
                        USBD_STATUS usb_status) {
  EWS_DEVICE *d =
      EwsDevice(WdfIoTargetGetDevice(WdfUsbTargetPipeGetIoTarget(pipe)));
  UNREFERENCED_PARAMETER(status);
  UNREFERENCED_PARAMETER(usb_status);
  /* Do not turn a failing device into an unbounded restart loop. */
  WdfSpinLockAcquire(d->event_lock);
  d->interrupt_failed = TRUE;
  WdfSpinLockRelease(d->event_lock);
  EwsDrain(d, STATUS_DEVICE_DATA_ERROR);
  EwsSignal(d, NULL);
  return FALSE;
}

NTSTATUS EwsPrepare(WDFDEVICE device, WDFCMRESLIST raw,
                    WDFCMRESLIST translated) {
  EWS_DEVICE *d = EwsDevice(device);
  WDF_USB_DEVICE_SELECT_CONFIG_PARAMS select;
  WDF_USB_CONTINUOUS_READER_CONFIG reader;
  NTSTATUS status;
  UNREFERENCED_PARAMETER(raw);
  UNREFERENCED_PARAMETER(translated);
  status = WdfUsbTargetDeviceCreate(device, WDF_NO_OBJECT_ATTRIBUTES, &d->usb);
  if (!NT_SUCCESS(status))
    return status;
  WDF_USB_DEVICE_SELECT_CONFIG_PARAMS_INIT_SINGLE_INTERFACE(&select);
  status =
      WdfUsbTargetDeviceSelectConfig(d->usb, WDF_NO_OBJECT_ATTRIBUTES, &select);
  if (!NT_SUCCESS(status))
    return status;
  WDFUSBINTERFACE interface =
      select.Types.SingleInterface.ConfiguredUsbInterface;
  UCHAR count = WdfUsbInterfaceGetNumConfiguredPipes(interface);
  for (UCHAR i = 0; i < count; i++) {
    WDF_USB_PIPE_INFORMATION info;
    WDF_USB_PIPE_INFORMATION_INIT(&info);
    WDFUSBPIPE pipe = WdfUsbInterfaceGetConfiguredPipe(interface, i, &info);
    if (info.PipeType == WdfUsbPipeTypeBulk) {
      unsigned at = WdfUsbTargetPipeIsInEndpoint(pipe) ? 0 : 1;
      if (d->pipes[at])
        return STATUS_DEVICE_CONFIGURATION_ERROR;
      d->pipes[at] = pipe;
      WdfUsbTargetPipeSetNoMaximumPacketSizeCheck(pipe);
    } else if (info.PipeType == WdfUsbPipeTypeInterrupt &&
               WdfUsbTargetPipeIsInEndpoint(pipe)) {
      if (d->pipes[2] || !info.MaximumPacketSize)
        return STATUS_DEVICE_CONFIGURATION_ERROR;
      d->pipes[2] = pipe;
      WDF_USB_CONTINUOUS_READER_CONFIG_INIT(&reader, EwsInterrupt, d,
                                            info.MaximumPacketSize);
      reader.NumPendingReads = 1;
      reader.EvtUsbTargetPipeReadersFailed = EwsReaderFailed;
      status = WdfUsbTargetPipeConfigContinuousReader(pipe, &reader);
      if (!NT_SUCCESS(status))
        return status;
    }
  }
  return d->pipes[0] && d->pipes[1] ? STATUS_SUCCESS
                                    : STATUS_DEVICE_CONFIGURATION_ERROR;
}

NTSTATUS EwsRelease(WDFDEVICE device, WDFCMRESLIST translated) {
  EWS_DEVICE *d = EwsDevice(device);
  UNREFERENCED_PARAMETER(translated);
  InterlockedExchange(&d->ready, FALSE);
  /* ReleaseHardware also follows failed preparation/D0 entry. */
  if (d->pipes[2])
    WdfIoTargetStop(WdfUsbTargetPipeGetIoTarget(d->pipes[2]),
                    WdfIoTargetCancelSentIo);
  EwsDrain(d, STATUS_DEVICE_NOT_CONNECTED);
  EwsSignal(d, NULL);
  if (d->usb)
    WdfObjectDelete(d->usb);
  d->usb = NULL;
  RtlZeroMemory(d->pipes, sizeof(d->pipes));
  return STATUS_SUCCESS;
}

NTSTATUS EwsD0Entry(WDFDEVICE device, WDF_POWER_DEVICE_STATE previous) {
  EWS_DEVICE *d = EwsDevice(device);
  NTSTATUS status = STATUS_SUCCESS;
  UNREFERENCED_PARAMETER(previous);
  WdfSpinLockAcquire(d->event_lock);
  d->interrupt_failed = FALSE;
  WdfSpinLockRelease(d->event_lock);
  if (d->pipes[2])
    status = WdfIoTargetStart(WdfUsbTargetPipeGetIoTarget(d->pipes[2]));
  InterlockedExchange(&d->ready, NT_SUCCESS(status));
  return status;
}

NTSTATUS EwsD0Exit(WDFDEVICE device, WDF_POWER_DEVICE_STATE target) {
  EWS_DEVICE *d = EwsDevice(device);
  UNREFERENCED_PARAMETER(target);
  InterlockedExchange(&d->ready, FALSE);
  WdfSpinLockAcquire(d->event_lock);
  d->interrupt_failed = TRUE;
  WdfSpinLockRelease(d->event_lock);
  if (d->pipes[2])
    WdfIoTargetStop(WdfUsbTargetPipeGetIoTarget(d->pipes[2]),
                    WdfIoTargetCancelSentIo);
  EwsDrain(d, STATUS_DEVICE_NOT_READY);
  EwsSignal(d, NULL);
  return STATUS_SUCCESS;
}

VOID EwsTransferComplete(WDFREQUEST request, WDFIOTARGET target,
                         PWDF_REQUEST_COMPLETION_PARAMS p, WDFCONTEXT context) {
  EWS_REQUEST *r = EwsRequest(request);
  NTSTATUS status = p->IoStatus.Status;
  size_t length = 0;
  UNREFERENCED_PARAMETER(target);
  UNREFERENCED_PARAMETER(context);
  if (NT_SUCCESS(status)) {
    PWDF_USB_REQUEST_COMPLETION_PARAMS usb =
        p->Type == WdfRequestTypeUsb ? p->Parameters.Usb.Completion : NULL;
    if (!usb || usb->Type != (r->write ? WdfUsbRequestTypePipeWrite
                                       : WdfUsbRequestTypePipeRead))
      status = STATUS_DEVICE_DATA_ERROR;
    else
      length = r->write ? usb->Parameters.PipeWrite.Length
                        : usb->Parameters.PipeRead.Length;
    if (length > r->length) {
      status = STATUS_DEVICE_DATA_ERROR;
      length = 0;
    }
  }
  WdfRequestCompleteWithInformation(request, status, length);
}

static void EwsTransfer(WDFQUEUE queue, WDFREQUEST request, size_t length,
                        BOOLEAN write) {
  EWS_DEVICE *d = EwsDevice(WdfIoQueueGetDevice(queue));
  WDFUSBPIPE pipe = d->pipes[write ? 1 : 0];
  WDFMEMORY memory;
  WDF_REQUEST_SEND_OPTIONS options;
  PWDF_REQUEST_SEND_OPTIONS send = NULL;
  NTSTATUS status;
  if (length > EWS_MAX_TRANSFER) {
    WdfRequestComplete(request, STATUS_INVALID_PARAMETER);
    return;
  }
  if (!InterlockedCompareExchange(&d->ready, 0, 0) || !pipe) {
    WdfRequestComplete(request, STATUS_DEVICE_NOT_READY);
    return;
  }
  if (InterlockedCompareExchange(&d->maintenance, 0, 0)) {
    WdfRequestComplete(request, STATUS_DEVICE_BUSY);
    return;
  }
  if (!length) {
    WdfRequestCompleteWithInformation(request, STATUS_SUCCESS, 0);
    return;
  }
  EwsRequest(request)->length = length;
  EwsRequest(request)->write = write;
  status = write ? WdfRequestRetrieveInputMemory(request, &memory)
                 : WdfRequestRetrieveOutputMemory(request, &memory);
  if (NT_SUCCESS(status))
    status =
        write
            ? WdfUsbTargetPipeFormatRequestForWrite(pipe, request, memory, NULL)
            : WdfUsbTargetPipeFormatRequestForRead(pipe, request, memory, NULL);
  if (NT_SUCCESS(status)) {
    ULONG ms =
        (ULONG)InterlockedCompareExchange(&d->timeouts[write ? 1 : 0], 0, 0);
    if (ms) {
      WDF_REQUEST_SEND_OPTIONS_INIT(&options, WDF_REQUEST_SEND_OPTION_TIMEOUT);
      WDF_REQUEST_SEND_OPTIONS_SET_TIMEOUT(&options, -((LONGLONG)ms * 10000));
      send = &options;
    }
    WdfRequestSetCompletionRoutine(request, EwsTransferComplete, NULL);
    if (WdfRequestSend(request, WdfUsbTargetPipeGetIoTarget(pipe), send))
      return;
    status = WdfRequestGetStatus(request);
  }
  WdfRequestComplete(request, status);
}

VOID EwsRead(WDFQUEUE queue, WDFREQUEST request, size_t length) {
  EwsTransfer(queue, request, length, FALSE);
}
VOID EwsWrite(WDFQUEUE queue, WDFREQUEST request, size_t length) {
  EwsTransfer(queue, request, length, TRUE);
}
VOID EwsStop(WDFQUEUE queue, WDFREQUEST request, ULONG flags) {
  UNREFERENCED_PARAMETER(queue);
  UNREFERENCED_PARAMETER(flags);
  /* The completion routine owns completion after cancellation, including races.
   */
  WdfRequestCancelSentRequest(request);
}

VOID EwsControlStop(WDFQUEUE queue, WDFREQUEST request, ULONG flags) {
  UNREFERENCED_PARAMETER(queue);
  UNREFERENCED_PARAMETER(request);
  UNREFERENCED_PARAMETER(flags);
  /* A maintenance worker retains ownership and must finish before D0 exit.
   * Do not acknowledge power stop while that worker can still use USB. */
}

static NTSTATUS EwsPipeAction(EWS_DEVICE *d, ULONG selector, BOOLEAN abort) {
  WDF_REQUEST_SEND_OPTIONS options;
  if (selector > 2 || !d->pipes[selector])
    return STATUS_INVALID_PARAMETER;
  WDFIOTARGET target = WdfUsbTargetPipeGetIoTarget(d->pipes[selector]);
  WdfIoTargetStop(target, WdfIoTargetCancelSentIo);
  WDF_REQUEST_SEND_OPTIONS_INIT(&options,
                                WDF_REQUEST_SEND_OPTION_IGNORE_TARGET_STATE |
                                    WDF_REQUEST_SEND_OPTION_TIMEOUT);
  WDF_REQUEST_SEND_OPTIONS_SET_TIMEOUT(&options, WDF_REL_TIMEOUT_IN_SEC(5));
  NTSTATUS status = abort
                        ? WdfUsbTargetPipeAbortSynchronously(d->pipes[selector],
                                                             NULL, &options)
                        : WdfUsbTargetPipeResetSynchronously(d->pipes[selector],
                                                             NULL, &options);
  NTSTATUS start = WdfIoTargetStart(target);
  return NT_SUCCESS(status) ? start : status;
}

VOID EwsMaintenance(WDFWORKITEM item) {
  EWS_DEVICE *d = EwsDevice(WdfWorkItemGetParentObject(item));
  WDFREQUEST request = d->maintenance_request;
  NTSTATUS status;
  if (WdfRequestIsCanceled(request))
    status = STATUS_CANCELLED;
  else if (d->maintenance_code == EWS_RESET_PORT) {
    for (unsigned i = 0; i < 3; i++)
      if (d->pipes[i])
        WdfIoTargetStop(WdfUsbTargetPipeGetIoTarget(d->pipes[i]),
                        WdfIoTargetCancelSentIo);
    status = WdfUsbTargetDeviceResetPortSynchronously(d->usb);
    for (unsigned i = 0; i < 3; i++)
      if (d->pipes[i]) {
        NTSTATUS start =
            WdfIoTargetStart(WdfUsbTargetPipeGetIoTarget(d->pipes[i]));
        if (NT_SUCCESS(status) && !NT_SUCCESS(start))
          status = start;
      }
  } else
    status = EwsPipeAction(d, d->maintenance_selector,
                           d->maintenance_code == EWS_ABORT_PIPE);
  if (WdfRequestIsCanceled(request))
    status = STATUS_CANCELLED;
  d->maintenance_request = NULL;
  InterlockedExchange(&d->maintenance, FALSE);
  /* No callback or driver wait lock is held while stopping targets or
   * completing this request. Completion may present the next request. */
  WdfRequestComplete(request, status);
}

static void EwsQueueMaintenance(EWS_DEVICE *d, WDFREQUEST request, ULONG code,
                                ULONG selector) {
  d->maintenance_request = request;
  d->maintenance_code = code;
  d->maintenance_selector = selector;
  InterlockedExchange(&d->maintenance, TRUE);
  WdfWorkItemEnqueue(d->maintenance_work);
}

static void EwsControlImpl(WDFQUEUE queue, WDFREQUEST request, ULONG code) {
  EWS_DEVICE *d = EwsDevice(WdfIoQueueGetDevice(queue));
  NTSTATUS status = STATUS_INVALID_DEVICE_REQUEST;
  ULONG_PTR information = 0;
  PVOID input = NULL, output = NULL;
  if (!InterlockedCompareExchange(&d->ready, 0, 0) || !d->usb) {
    status = STATUS_DEVICE_NOT_READY;
    goto done;
  }
  if (code == EWS_GET_TIMEOUT || code == EWS_SET_TIMEOUT ||
      code == EWS_RESET_PIPE || code == EWS_ABORT_PIPE) {
    ULONG args[2] = {0, 0};
    size_t bytes = code == EWS_SET_TIMEOUT ? 8 : 4;
    status = WdfRequestRetrieveInputBuffer(request, bytes, &input, NULL);
    if (!NT_SUCCESS(status))
      goto done;
    RtlCopyMemory(args, input, bytes);
    if (args[0] > 3 ||
        (args[0] == 3 && (code == EWS_RESET_PIPE || code == EWS_ABORT_PIPE))) {
      status = STATUS_INVALID_PARAMETER;
      goto done;
    }
    if (code == EWS_GET_TIMEOUT) {
      ULONG value = 0;
      status = WdfRequestRetrieveOutputBuffer(request, 4, &output, NULL);
      if (!NT_SUCCESS(status))
        goto done;
      for (unsigned i = 0; i < 3; i++) {
        ULONG timeout =
            (ULONG)InterlockedCompareExchange(&d->timeouts[i], 0, 0);
        if ((args[0] == 3 && timeout > value) || args[0] == i)
          value = timeout;
      }
      RtlCopyMemory(output, &value, 4);
      information = 4;
    } else if (code == EWS_SET_TIMEOUT) {
      for (unsigned i = 0; i < 3; i++)
        if (args[0] == 3 || args[0] == i)
          InterlockedExchange(&d->timeouts[i], (LONG)args[1]);
    } else {
      if (!d->pipes[args[0]]) {
        status = STATUS_INVALID_PARAMETER;
        goto done;
      }
      EwsQueueMaintenance(d, request, code, args[0]);
      return;
    }
  } else if (code == EWS_DEVICE_DESCRIPTOR) {
    status = WdfRequestRetrieveOutputBuffer(
        request, sizeof(USB_DEVICE_DESCRIPTOR), &output, NULL);
    if (NT_SUCCESS(status)) {
      WdfUsbTargetDeviceGetDeviceDescriptor(d->usb, output);
      information = sizeof(USB_DEVICE_DESCRIPTOR);
    }
  } else if (code == EWS_CONFIGURATION) {
    USHORT bytes = 0;
    status = WdfUsbTargetDeviceRetrieveConfigDescriptor(d->usb, NULL, &bytes);
    if (status == STATUS_BUFFER_TOO_SMALL &&
        bytes >= sizeof(USB_CONFIGURATION_DESCRIPTOR)) {
      status = WdfRequestRetrieveOutputBuffer(request, bytes, &output, NULL);
      if (NT_SUCCESS(status)) {
        status =
            WdfUsbTargetDeviceRetrieveConfigDescriptor(d->usb, output, &bytes);
        if (NT_SUCCESS(status))
          information = bytes;
      }
    }
  } else if (code == EWS_STRING) {
    USHORT characters = 0;
    UCHAR index;
    status = WdfRequestRetrieveInputBuffer(request, 1, &input, NULL);
    if (!NT_SUCCESS(status))
      goto done;
    index = *(PUCHAR)input;
    status = WdfUsbTargetDeviceQueryString(d->usb, NULL, NULL, NULL,
                                           &characters, index, 0x409);
    if ((NT_SUCCESS(status) || status == STATUS_BUFFER_OVERFLOW ||
         status == STATUS_BUFFER_TOO_SMALL) &&
        characters) {
      size_t capacity = (size_t)characters * sizeof(USHORT);
      status = WdfRequestRetrieveOutputBuffer(request, capacity, &output, NULL);
      if (NT_SUCCESS(status)) {
        status = WdfUsbTargetDeviceQueryString(d->usb, NULL, NULL, output,
                                               &characters, index, 0x409);
        if (NT_SUCCESS(status) &&
            (size_t)characters * sizeof(USHORT) <= capacity)
          information = (ULONG_PTR)characters * sizeof(USHORT);
        else if (NT_SUCCESS(status))
          status = STATUS_DEVICE_DATA_ERROR;
      }
    }
  } else if (code == EWS_RESET_PORT) {
    EwsQueueMaintenance(d, request, code, 0);
    return;
  } else if (code == EWS_WAIT_INTERRUPT && d->pipes[2]) {
    WdfSpinLockAcquire(d->event_lock);
    if (d->interrupt_failed)
      status = STATUS_DEVICE_NOT_READY;
    else if (InterlockedIncrement(&d->waiters) > EWS_MAX_WAITERS) {
      InterlockedDecrement(&d->waiters);
      status = STATUS_DEVICE_BUSY;
    } else {
      status = WdfRequestForwardToIoQueue(request, d->wait_queue);
      if (!NT_SUCCESS(status))
        InterlockedDecrement(&d->waiters);
    }
    WdfSpinLockRelease(d->event_lock);
    if (NT_SUCCESS(status))
      return;
  } else if (code == EWS_REGISTER_EVENT && d->pipes[2]) {
    WDFFILEOBJECT file = WdfRequestGetFileObject(request);
    EWS_REQUEST *r = EwsRequest(request);
    if (!file || !r->event) {
      status = STATUS_INVALID_HANDLE;
      goto done;
    }
    WdfSpinLockAcquire(d->event_lock);
    if (d->interrupt_failed)
      status = STATUS_DEVICE_NOT_READY;
    else if (EwsFile(file)->closing)
      status = STATUS_FILE_CLOSED;
    else if (d->event)
      status = STATUS_DEVICE_BUSY;
    else {
      d->event = r->event;
      r->event = NULL;
      d->event_owner = file;
      status = STATUS_SUCCESS;
    }
    WdfSpinLockRelease(d->event_lock);
  } else if (code == EWS_UNREGISTER_EVENT && d->pipes[2]) {
    WDFFILEOBJECT file = WdfRequestGetFileObject(request);
    if (file) {
      EwsSignal(d, file);
      status = STATUS_SUCCESS;
    } else
      status = STATUS_INVALID_HANDLE;
  }
done:
  EwsRequestCleanup(request);
  WdfRequestCompleteWithInformation(request, status,
                                    NT_SUCCESS(status) ? information : 0);
}

VOID EwsControl(WDFQUEUE queue, WDFREQUEST request, size_t output_length,
                size_t input_length, ULONG code) {
  UNREFERENCED_PARAMETER(output_length);
  UNREFERENCED_PARAMETER(input_length);
  EwsControlImpl(queue, request, code);
}

NTSTATUS EwsAdd(WDFDRIVER driver, PWDFDEVICE_INIT init) {
  WDF_PNPPOWER_EVENT_CALLBACKS power;
  WDF_OBJECT_ATTRIBUTES attributes, request_attributes, file_attributes,
      queue_attributes;
  WDF_WORKITEM_CONFIG work;
  WDF_FILEOBJECT_CONFIG files;
  WDF_IO_QUEUE_CONFIG queue;
  WDFDEVICE device;
  WDFQUEUE io_queue;
  NTSTATUS status;
  UNREFERENCED_PARAMETER(driver);
  WdfDeviceInitSetDeviceType(init, FILE_DEVICE_UNKNOWN);
  WdfDeviceInitSetIoType(init, WdfDeviceIoBuffered);
  WDF_PNPPOWER_EVENT_CALLBACKS_INIT(&power);
  power.EvtDevicePrepareHardware = EwsPrepare;
  power.EvtDeviceReleaseHardware = EwsRelease;
  power.EvtDeviceD0Entry = EwsD0Entry;
  power.EvtDeviceD0Exit = EwsD0Exit;
  WdfDeviceInitSetPnpPowerEventCallbacks(init, &power);
  WdfDeviceInitSetIoInCallerContextCallback(init, EwsCaller);
  WDF_OBJECT_ATTRIBUTES_INIT_CONTEXT_TYPE(&request_attributes, EWS_REQUEST);
  request_attributes.EvtCleanupCallback = EwsRequestCleanup;
  WdfDeviceInitSetRequestAttributes(init, &request_attributes);
  WDF_FILEOBJECT_CONFIG_INIT(&files, EwsFileCreate, WDF_NO_EVENT_CALLBACK,
                             EwsFileCleanup);
  WDF_OBJECT_ATTRIBUTES_INIT_CONTEXT_TYPE(&file_attributes, EWS_FILE);
  WdfDeviceInitSetFileObjectConfig(init, &files, &file_attributes);
  WDF_OBJECT_ATTRIBUTES_INIT_CONTEXT_TYPE(&attributes, EWS_DEVICE);
  /* Separate queue locks; no shared callback lock across target-stop waits. */
  attributes.SynchronizationScope = WdfSynchronizationScopeNone;
  attributes.ExecutionLevel = WdfExecutionLevelPassive;
  status = WdfDeviceCreate(&init, &attributes, &device);
  if (!NT_SUCCESS(status))
    return status;
  EWS_DEVICE *d = EwsDevice(device);
  d->device = device;
  WDF_OBJECT_ATTRIBUTES_INIT(&attributes);
  attributes.ParentObject = device;
  status = WdfSpinLockCreate(&attributes, &d->event_lock);
  if (!NT_SUCCESS(status))
    return status;
  WDF_WORKITEM_CONFIG_INIT(&work, EwsMaintenance);
  work.AutomaticSerialization = FALSE;
  status = WdfWorkItemCreate(&work, &attributes, &d->maintenance_work);
  if (!NT_SUCCESS(status))
    return status;
  WDF_IO_QUEUE_CONFIG_INIT_DEFAULT_QUEUE(&queue, WdfIoQueueDispatchSequential);
  queue.EvtIoDeviceControl = EwsControl;
  queue.EvtIoStop = EwsControlStop;
  WDF_OBJECT_ATTRIBUTES_INIT(&queue_attributes);
  queue_attributes.SynchronizationScope = WdfSynchronizationScopeQueue;
  queue_attributes.ExecutionLevel = WdfExecutionLevelPassive;
  status = WdfIoQueueCreate(device, &queue, &queue_attributes, WDF_NO_HANDLE);
  if (!NT_SUCCESS(status))
    return status;
  WDF_IO_QUEUE_CONFIG_INIT(&queue, WdfIoQueueDispatchSequential);
  queue.EvtIoRead = EwsRead;
  queue.EvtIoStop = EwsStop;
  status = WdfIoQueueCreate(device, &queue, &queue_attributes, &io_queue);
  if (!NT_SUCCESS(status))
    return status;
  status = WdfDeviceConfigureRequestDispatching(device, io_queue,
                                                WdfRequestTypeRead);
  if (!NT_SUCCESS(status))
    return status;
  WDF_IO_QUEUE_CONFIG_INIT(&queue, WdfIoQueueDispatchSequential);
  queue.EvtIoWrite = EwsWrite;
  queue.EvtIoStop = EwsStop;
  status = WdfIoQueueCreate(device, &queue, &queue_attributes, &io_queue);
  if (!NT_SUCCESS(status))
    return status;
  status = WdfDeviceConfigureRequestDispatching(device, io_queue,
                                                WdfRequestTypeWrite);
  if (!NT_SUCCESS(status))
    return status;
  WDF_IO_QUEUE_CONFIG_INIT(&queue, WdfIoQueueDispatchManual);
  queue.PowerManaged = WdfFalse;
  queue.EvtIoCanceledOnQueue = EwsWaitCanceled;
  status = WdfIoQueueCreate(device, &queue, WDF_NO_OBJECT_ATTRIBUTES,
                            &d->wait_queue);
  if (!NT_SUCCESS(status))
    return status;
  return WdfDeviceCreateDeviceInterface(device, &ews_interface, NULL);
}

NTSTATUS DriverEntry(PDRIVER_OBJECT object, PUNICODE_STRING path) {
  WDF_DRIVER_CONFIG config;
  WDF_DRIVER_CONFIG_INIT(&config, EwsAdd);
  return WdfDriverCreate(object, path, WDF_NO_OBJECT_ATTRIBUTES, &config,
                         WDF_NO_HANDLE);
}
