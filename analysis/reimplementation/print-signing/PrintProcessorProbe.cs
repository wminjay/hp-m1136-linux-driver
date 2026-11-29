// SPDX-License-Identifier: GPL-2.0-or-later
using System;
using System.ComponentModel;
using System.Runtime.InteropServices;

public static class M1136PrintProcessorProbe
{
    private const string Processor = "M1136Imf";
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
