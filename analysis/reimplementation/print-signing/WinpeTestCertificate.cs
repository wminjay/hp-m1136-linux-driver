// SPDX-License-Identifier: GPL-2.0-or-later
using System;
using System.IO;
using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;
using System.Text.RegularExpressions;
using Microsoft.Win32;

internal static class WinpeTestCertificate
{
    private static readonly StoreName[] Stores = { StoreName.Root, StoreName.TrustedPublisher };

    private static bool Present(X509Store store, X509Certificate2 certificate)
    {
        return store.Certificates.Find(X509FindType.FindByThumbprint,
            certificate.Thumbprint, false).Count == 1;
    }

    private static void ChangeStore(StoreName name, X509Certificate2 certificate, bool add)
    {
        using (var store = new X509Store(name, StoreLocation.LocalMachine))
        {
            store.Open(OpenFlags.ReadWrite);
            if (add)
                store.Add(certificate);
            else if (Present(store, certificate))
                store.Remove(certificate);
            if (Present(store, certificate) != add)
                throw new InvalidOperationException("Certificate store readback failed: " + name);
        }
    }

    private static bool ExpectedCertificate(X509Certificate2 certificate, string[] args)
    {
        if (certificate.HasPrivateKey || certificate.Subject != certificate.Issuer)
            return false;
        bool ewsSubject = Regex.IsMatch(certificate.Subject, @"\ACN=M1136 EWS WinPE Lab [0-9a-f]{32}\z");
        if (args.Length == 2)
            return ewsSubject;
        if ((!ewsSubject && certificate.Subject != "CN=M1136 Print Catalog Lab" &&
             certificate.Subject != "CN=M1136 WIA Catalog Lab" &&
             certificate.Subject != "CN=M1136 USBSCAN Disposable Test" &&
             certificate.Subject != "CN=M1136 USBPRINT Disposable Test") ||
            !Regex.IsMatch(args[2], @"\A[0-9a-fA-F]{64}\z"))
            return false;
        using (var hash = SHA256.Create())
        {
            string actual = BitConverter.ToString(hash.ComputeHash(certificate.RawData)).Replace("-", "");
            return actual.Equals(args[2], StringComparison.OrdinalIgnoreCase);
        }
    }

    private static int Main(string[] args)
    {
        try
        {
            if ((args.Length != 2 && args.Length != 3) || (args[0] != "add" && args[0] != "remove"))
                throw new ArgumentException("Usage: WinpeTestCertificate add|remove public.cer [certificate-sha256]");
            using (var miniNt = Registry.LocalMachine.OpenSubKey(@"SYSTEM\CurrentControlSet\Control\MiniNT"))
                if (miniNt == null ||
                    !new DriveInfo(Environment.GetEnvironmentVariable("SystemDrive")).VolumeLabel.Equals(
                        "M1136WINPE", StringComparison.Ordinal))
                    throw new InvalidOperationException("Run inside the M1136 WinPE lab disk.");

            bool add = args[0] == "add";
            using (var certificate = new X509Certificate2(File.ReadAllBytes(args[1])))
            {
                if (!ExpectedCertificate(certificate, args))
                    throw new InvalidOperationException("Expected the public M1136 WinPE test certificate.");
                try
                {
                    foreach (StoreName store in Stores)
                        ChangeStore(store, certificate, add);
                }
                catch
                {
                    if (add)
                        foreach (StoreName store in Stores)
                            ChangeStore(store, certificate, false);
                    throw;
                }
                Console.WriteLine((add ? "Added " : "Removed ") + certificate.Thumbprint);
            }
            return 0;
        }
        catch (Exception error)
        {
            Console.Error.WriteLine(error.Message);
            return 1;
        }
    }
}
