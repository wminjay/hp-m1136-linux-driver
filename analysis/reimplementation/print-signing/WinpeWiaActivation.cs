// SPDX-License-Identifier: GPL-2.0-or-later
using System;
using System.Runtime.InteropServices;

internal static class WinpeWiaActivation
{
    [DllImport("ole32.dll", ExactSpelling = true)]
    private static extern int CoInitializeEx(IntPtr reserved, uint apartment);

    [DllImport("ole32.dll", ExactSpelling = true)]
    private static extern void CoUninitialize();

    [DllImport("ole32.dll", ExactSpelling = true)]
    private static extern int CoCreateInstance(ref Guid clsid, IntPtr outer,
        uint context, ref Guid iid, out IntPtr instance);

    private static bool Activate(string name, Guid clsid)
    {
        var iid = new Guid("00000000-0000-0000-C000-000000000046");
        IntPtr instance;
        int status = CoCreateInstance(ref clsid, IntPtr.Zero, 1, ref iid, out instance);
        if (instance != IntPtr.Zero)
            Marshal.Release(instance);
        Console.WriteLine("{0}=0x{1:X8}", name, status);
        return status == 0 && instance != IntPtr.Zero;
    }

    [STAThread]
    private static int Main()
    {
        int initialized = CoInitializeEx(IntPtr.Zero, 2);
        if (initialized < 0)
        {
            Console.WriteLine("CoInitializeEx=0x{0:X8}", initialized);
            return 1;
        }
        try
        {
            bool driver = Activate("WIA", new Guid("E58A949C-F7CB-4450-8420-B3FBF851060A"));
            bool filter = Activate("Filter", new Guid("0820FCB8-4B73-4D18-B73C-C62F6B5410EC"));
            return driver && filter ? 0 : 1;
        }
        finally
        {
            CoUninitialize();
        }
    }
}
