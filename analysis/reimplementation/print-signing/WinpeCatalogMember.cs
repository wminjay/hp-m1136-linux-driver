// SPDX-License-Identifier: GPL-2.0-or-later
using System;
using System.ComponentModel;
using System.IO;
using System.Runtime.InteropServices;
using Microsoft.Win32.SafeHandles;

internal static class WinpeCatalogMember
{
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    private struct CatalogInfo
    {
        public uint Size, Version;
        public string CatalogPath, MemberTag, MemberPath;
        public IntPtr File, Hash;
        public uint HashSize;
        public IntPtr Context, Admin;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct TrustData
    {
        public uint Size;
        public IntPtr PolicyData, SipData;
        public uint Ui, Revocation, Choice;
        public IntPtr Subject;
        public uint StateAction;
        public IntPtr StateData, Url;
        public uint ProviderFlags, UiContext;
        public IntPtr SignatureSettings;
    }

    [DllImport("wintrust.dll", CharSet = CharSet.Unicode, ExactSpelling = true, SetLastError = true)]
    private static extern bool CryptCATAdminAcquireContext2(out IntPtr admin, IntPtr subsystem,
        string algorithm, IntPtr policy, uint flags);

    [DllImport("wintrust.dll", ExactSpelling = true, SetLastError = true)]
    private static extern bool CryptCATAdminCalcHashFromFileHandle2(IntPtr admin, SafeFileHandle file,
        ref uint size, [Out] byte[] hash, uint flags);

    [DllImport("wintrust.dll", ExactSpelling = true, SetLastError = true)]
    private static extern bool CryptCATAdminReleaseContext(IntPtr admin, uint flags);

    [DllImport("wintrust.dll", ExactSpelling = true)]
    private static extern int WinVerifyTrust(IntPtr window, ref Guid action, ref TrustData data);

    private static int Verify(IntPtr admin, string catalog, string member)
    {
        using (var file = File.Open(member, FileMode.Open, FileAccess.Read, FileShare.Read))
        {
            byte[] hash = new byte[32];
            uint size = (uint)hash.Length;
            if (!CryptCATAdminCalcHashFromFileHandle2(admin, file.SafeFileHandle, ref size, hash, 0))
                throw new Win32Exception();
            if (size != hash.Length)
                throw new InvalidOperationException("Expected SHA-256 member hash.");

            var info = new CatalogInfo {
                Size = (uint)Marshal.SizeOf(typeof(CatalogInfo)),
                CatalogPath = catalog,
                MemberPath = member,
                MemberTag = BitConverter.ToString(hash).Replace("-", ""),
                File = file.SafeFileHandle.DangerousGetHandle(),
                HashSize = size,
                Admin = admin
            };
            var pinnedHash = GCHandle.Alloc(hash, GCHandleType.Pinned);
            IntPtr subject = IntPtr.Zero;
            bool stored = false;
            try
            {
                info.Hash = pinnedHash.AddrOfPinnedObject();
                subject = Marshal.AllocHGlobal((int)info.Size);
                Marshal.StructureToPtr(info, subject, false);
                stored = true;
                var action = new Guid("00AAC56B-CD44-11D0-8CC2-00C04FC295EE");
                var trust = new TrustData {
                    Size = (uint)Marshal.SizeOf(typeof(TrustData)),
                    Ui = 2, // WTD_UI_NONE
                    Choice = 2, // WTD_CHOICE_CATALOG
                    Subject = subject,
                    StateAction = 1, // WTD_STATEACTION_VERIFY
                    ProviderFlags = 0x1000 // WTD_CACHE_ONLY_URL_RETRIEVAL
                };
                int result = WinVerifyTrust(new IntPtr(-1), ref action, ref trust);
                trust.StateAction = 2; // WTD_STATEACTION_CLOSE
                int close = WinVerifyTrust(new IntPtr(-1), ref action, ref trust);
                if (close != 0)
                    throw new InvalidOperationException("WinVerifyTrust state cleanup failed.");
                return result;
            }
            finally
            {
                if (stored)
                    Marshal.DestroyStructure(subject, typeof(CatalogInfo));
                if (subject != IntPtr.Zero)
                    Marshal.FreeHGlobal(subject);
                pinnedHash.Free();
            }
        }
    }

    private static int Main(string[] args)
    {
        try
        {
            if (args.Length != 2)
                throw new ArgumentException("Usage: WinpeCatalogMember catalog.cat member");
            IntPtr admin;
            if (!CryptCATAdminAcquireContext2(out admin, IntPtr.Zero, "SHA256", IntPtr.Zero, 0))
                throw new Win32Exception();
            try
            {
                int status = Verify(admin, Path.GetFullPath(args[0]), Path.GetFullPath(args[1]));
                Console.WriteLine("WinVerifyTrust=0x{0:X8}", status);
                return status == 0 ? 0 : 1;
            }
            finally
            {
                if (!CryptCATAdminReleaseContext(admin, 0))
                    throw new Win32Exception();
            }
        }
        catch (Exception error)
        {
            Console.Error.WriteLine(error.Message);
            return 2;
        }
    }
}
