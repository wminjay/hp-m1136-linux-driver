// SPDX-License-Identifier: GPL-2.0-or-later
using System;
using System.ComponentModel;
using System.Runtime.InteropServices;

public static class M1136PrintProcessorProbe
{
    private const string Processor = "M1136Imf";
    private const string MonitorName = "M1136 Independent Language Monitor";
    private const int InsufficientBuffer = 122;
    private const int MaxBuffer = 1024 * 1024;

    [DllImport("winspool.drv", CharSet = CharSet.Unicode, ExactSpelling = true, SetLastError = true)]
    private static extern bool EnumPrintProcessorsW(string server, string environment, int level,
        IntPtr buffer, int size, out int needed, out int count);

    [DllImport("winspool.drv", CharSet = CharSet.Unicode, ExactSpelling = true, SetLastError = true)]
    private static extern bool GetPrintProcessorDirectoryW(string server, string environment, int level,
        IntPtr buffer, int size, out int needed);

    [DllImport("winspool.drv", CharSet = CharSet.Unicode, ExactSpelling = true, SetLastError = true)]
    private static extern bool DeletePrintProcessorW(string server, string environment, string name);

    [DllImport("winspool.drv", CharSet = CharSet.Unicode, ExactSpelling = true, SetLastError = true)]
    private static extern bool AddPrintProcessorW(string server, string environment, string path, string name);

    [DllImport("winspool.drv", CharSet = CharSet.Unicode, ExactSpelling = true, SetLastError = true)]
    private static extern bool EnumMonitorsW(string server, int level,
        IntPtr buffer, int size, out int needed, out int count);

    [DllImport("winspool.drv", CharSet = CharSet.Unicode, ExactSpelling = true, SetLastError = true)]
    private static extern bool DeleteMonitorW(string server, string environment, string name);

    [StructLayout(LayoutKind.Sequential)]
    private struct PrinterDefaults
    {
        public IntPtr Datatype, DevMode;
        public uint Access;
    }

    [DllImport("winspool.drv", CharSet = CharSet.Unicode, ExactSpelling = true, SetLastError = true)]
    private static extern bool OpenPrinterW(string name, out IntPtr handle, ref PrinterDefaults defaults);

    [DllImport("winspool.drv", ExactSpelling = true, SetLastError = true)]
    private static extern bool ClosePrinter(IntPtr handle);

    [DllImport("winspool.drv", CharSet = CharSet.Unicode, ExactSpelling = true, SetLastError = true)]
    private static extern bool GetPrinterDriverW(IntPtr handle, string environment, int level,
        IntPtr buffer, int size, out int needed);

    [DllImport("winspool.drv", CharSet = CharSet.Unicode, ExactSpelling = true, SetLastError = true)]
    private static extern bool GetPrinterW(IntPtr handle, int level, IntPtr buffer, int size, out int needed);

    [DllImport("winspool.drv", CharSet = CharSet.Unicode, ExactSpelling = true)]
    private static extern uint GetPrinterDataW(IntPtr handle, string name, IntPtr type,
        IntPtr data, uint size, out uint needed);

    [DllImport("winspool.drv", CharSet = CharSet.Unicode, ExactSpelling = true, SetLastError = true)]
    private static extern bool SetPrinterW(IntPtr handle, int level, IntPtr printer, int command);

    public static string GetLanguageMonitorDll()
    {
        const int level = 2;
        int needed, count;
        if (EnumMonitorsW(null, level, IntPtr.Zero, 0, out needed, out count))
        {
            if (count != 0)
                throw new InvalidOperationException("Invalid language monitor inventory.");
            return null;
        }
        CheckBufferSize(needed);
        int size = needed;
        int stride = 3 * IntPtr.Size;
        IntPtr buffer = Marshal.AllocHGlobal(size);
        try
        {
            if (!EnumMonitorsW(null, level, buffer, size, out needed, out count))
                throw new Win32Exception(Marshal.GetLastWin32Error());
            if (count < 0 || count > size / stride)
                throw new InvalidOperationException("Invalid language monitor count.");
            string dll = null;
            for (int i = 0; i < count; i++)
            {
                string name = ReadBufferString(buffer, size, i * stride, count * stride);
                if (String.Equals(name, MonitorName, StringComparison.OrdinalIgnoreCase))
                {
                    if (dll != null)
                        throw new InvalidOperationException("Duplicate language monitor registration.");
                    dll = ReadBufferString(buffer, size, i * stride + 2 * IntPtr.Size, count * stride);
                }
            }
            return dll;
        }
        finally { Marshal.FreeHGlobal(buffer); }
    }

    public static void RemoveLanguageMonitor()
    {
        if (!DeleteMonitorW(null, null, MonitorName))
            throw new Win32Exception(Marshal.GetLastWin32Error());
    }

    public static string GetQueueLanguageMonitor(string queue)
    {
        IntPtr handle;
        PrinterDefaults defaults = new PrinterDefaults { Access = 8 };
        if (!OpenPrinterW(queue, out handle, ref defaults))
            throw new Win32Exception(Marshal.GetLastWin32Error());
        try
        {
            int size;
            if (GetPrinterDriverW(handle, null, 3, IntPtr.Zero, 0, out size))
                throw new InvalidOperationException("Invalid printer driver information size.");
            CheckBufferSize(size);
            IntPtr buffer = Marshal.AllocHGlobal(size);
            try
            {
                int needed;
                if (!GetPrinterDriverW(handle, null, 3, buffer, size, out needed))
                    throw new Win32Exception(Marshal.GetLastWin32Error());
                // DRIVER_INFO_3W starts with cVersion, followed by nine pointers.
                return ReadBufferString(buffer, size, 8 * IntPtr.Size, 10 * IntPtr.Size);
            }
            finally { Marshal.FreeHGlobal(buffer); }
        }
        finally { ClosePrinter(handle); }
    }

    public sealed class ProcessorCapabilities
    {
        public uint short_needed;
        public string level1_hex, level2_hex;
    }

    public sealed class QueueProcessorCapabilities
    {
        public ProcessorCapabilities raw, imf;
    }

    public static QueueProcessorCapabilities GetQueueProcessorCapabilities(string queue)
    {
        IntPtr handle;
        PrinterDefaults defaults = new PrinterDefaults { Access = 8 };
        if (!OpenPrinterW(queue, out handle, ref defaults))
            throw new Win32Exception(Marshal.GetLastWin32Error());
        try
        {
            return new QueueProcessorCapabilities {
                raw = ReadProcessorCapabilities(handle, "PrintProcCaps_RAW", 1),
                imf = ReadProcessorCapabilities(handle, "PrintProcCaps_IMF", 32767),
            };
        }
        finally { ClosePrinter(handle); }
    }

    private static ProcessorCapabilities ReadProcessorCapabilities(IntPtr handle, string value, uint copies)
    {
        uint needed;
        uint status = GetPrinterDataW(handle, value, IntPtr.Zero, IntPtr.Zero, 0, out needed);
        if (status != 234 || needed != 36)
            throw new InvalidOperationException(value + " size query returned " + status + " / " + needed + ".");
        return new ProcessorCapabilities {
            short_needed = needed,
            level1_hex = ReadCapabilityBytes(handle, value, 16, 1, copies),
            level2_hex = ReadCapabilityBytes(handle, value, 36, 2, copies),
        };
    }

    private static string ReadCapabilityBytes(IntPtr handle, string value, int size, uint level, uint copies)
    {
        IntPtr buffer = Marshal.AllocHGlobal(size);
        try
        {
            for (int offset = 0; offset < size; ++offset)
                Marshal.WriteByte(buffer, offset, 0xa5);
            uint needed;
            uint status = GetPrinterDataW(handle, value, IntPtr.Zero, buffer, (uint)size, out needed);
            if (status != 0 || needed != size)
                throw new InvalidOperationException(value + " level " + level + " returned " + status + " / " + needed + ".");
            byte[] bytes = new byte[size];
            Marshal.Copy(buffer, bytes, 0, size);
            if (BitConverter.ToUInt32(bytes, 0) != level || BitConverter.ToUInt32(bytes, 4) != 1 ||
                BitConverter.ToUInt32(bytes, 8) != 0 || BitConverter.ToUInt32(bytes, 12) != copies)
                throw new InvalidOperationException(value + " returned the wrong processor capabilities.");
            for (int offset = 16; offset < size; ++offset)
                if (bytes[offset] != 0)
                    throw new InvalidOperationException(value + " returned unexpected extended capability flags.");
            return BitConverter.ToString(bytes).Replace("-", "").ToLowerInvariant();
        }
        finally { Marshal.FreeHGlobal(buffer); }
    }

    public static void SetQueueBidi(string queue, bool enabled)
    {
        IntPtr handle;
        PrinterDefaults defaults = new PrinterDefaults { Access = 12 };
        if (!OpenPrinterW(queue, out handle, ref defaults))
            throw new Win32Exception(Marshal.GetLastWin32Error());
        try
        {
            int size;
            if (GetPrinterW(handle, 2, IntPtr.Zero, 0, out size))
                throw new InvalidOperationException("Invalid printer queue information size.");
            CheckBufferSize(size);
            IntPtr buffer = Marshal.AllocHGlobal(size);
            try
            {
                int needed;
                if (!GetPrinterW(handle, 2, buffer, size, out needed))
                    throw new Win32Exception(Marshal.GetLastWin32Error());
                // PRINTER_INFO_2W has 13 pointers before Attributes.
                int offset = 13 * IntPtr.Size;
                if (size < offset + 8 * sizeof(int))
                    throw new InvalidOperationException("Truncated printer queue information.");
                const int enableBidi = 0x800;
                int attributes = Marshal.ReadInt32(buffer, offset);
                int requested = enabled ? attributes | enableBidi : attributes & ~enableBidi;
                if (attributes == requested)
                    return;
                Marshal.WriteInt32(buffer, offset, requested);
                // A null security descriptor leaves the queue ACL alone.
                Marshal.WriteIntPtr(buffer, 12 * IntPtr.Size, IntPtr.Zero);
                if (!SetPrinterW(handle, 2, buffer, 0))
                    throw new Win32Exception(Marshal.GetLastWin32Error());
            }
            finally { Marshal.FreeHGlobal(buffer); }
        }
        finally { ClosePrinter(handle); }
    }

    private static string ReadBufferString(IntPtr buffer, int size, int field, int minimum)
    {
        if (minimum > size || field < 0 || field > size - IntPtr.Size)
            throw new InvalidOperationException("Invalid printer information field.");
        IntPtr pointer = Marshal.ReadIntPtr(buffer, field);
        long offset = pointer.ToInt64() - buffer.ToInt64();
        if (offset < minimum || offset > size - 2 || offset % 2 != 0)
            throw new InvalidOperationException("Invalid printer information string pointer.");
        return ReadString(pointer, size - (int)offset);
    }

    public static bool IsRegistered()
    {
        int needed, count;
        if (EnumPrintProcessorsW(null, null, 1, IntPtr.Zero, 0, out needed, out count))
        {
            if (count != 0)
                throw new InvalidOperationException("Invalid print processor inventory.");
            return false;
        }
        CheckBufferSize(needed);
        int size = needed;
        IntPtr buffer = Marshal.AllocHGlobal(size);
        try
        {
            if (!EnumPrintProcessorsW(null, null, 1, buffer, size, out needed, out count))
                throw new Win32Exception(Marshal.GetLastWin32Error());
            if (count < 0 || count > size / IntPtr.Size)
                throw new InvalidOperationException("Invalid print processor count.");
            for (int i = 0; i < count; i++)
            {
                IntPtr name = Marshal.ReadIntPtr(buffer, i * IntPtr.Size);
                long offset = name.ToInt64() - buffer.ToInt64();
                if (offset < count * IntPtr.Size || offset > size - 2 || offset % 2 != 0)
                    throw new InvalidOperationException("Invalid print processor name pointer.");
                if (String.Equals(ReadString(name, size - (int)offset), Processor, StringComparison.OrdinalIgnoreCase))
                    return true;
            }
            return false;
        }
        finally { Marshal.FreeHGlobal(buffer); }
    }

    public static string GetDirectory()
    {
        int needed;
        if (GetPrintProcessorDirectoryW(null, null, 1, IntPtr.Zero, 0, out needed))
            throw new InvalidOperationException("Invalid print processor directory size.");
        CheckBufferSize(needed);
        int size = needed;
        IntPtr buffer = Marshal.AllocHGlobal(size);
        try
        {
            if (!GetPrintProcessorDirectoryW(null, null, 1, buffer, size, out needed))
                throw new Win32Exception(Marshal.GetLastWin32Error());
            return ReadString(buffer, size);
        }
        finally { Marshal.FreeHGlobal(buffer); }
    }

    public static void RemoveRegistration()
    {
        if (!DeletePrintProcessorW(null, null, Processor))
            throw new Win32Exception(Marshal.GetLastWin32Error());
    }

    public static void Register(string path)
    {
        if (!AddPrintProcessorW(null, null, path, Processor))
            throw new Win32Exception(Marshal.GetLastWin32Error());
    }

    private static void CheckBufferSize(int size)
    {
        int error = Marshal.GetLastWin32Error();
        if (error != InsufficientBuffer)
            throw new Win32Exception(error);
        if (size < 2 || size > MaxBuffer)
            throw new InvalidOperationException("Invalid print processor buffer size.");
    }

    private static string ReadString(IntPtr text, int bytes)
    {
        for (int offset = 0; offset + 1 < bytes; offset += 2)
            if (Marshal.ReadInt16(text, offset) == 0)
                return Marshal.PtrToStringUni(text, offset / 2);
        throw new InvalidOperationException("Unterminated print processor string.");
    }
}
