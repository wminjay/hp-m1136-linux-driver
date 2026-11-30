// SPDX-License-Identifier: GPL-2.0-or-later
using System;
using System.IO;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;

public static class WiaRawProbe
{
    const int ToneContrast = -1000;
    const int PageBytes = 80 + 228 * 75;
    static int RowBytes(int depth) { return ((75 * depth + 31) / 32) * 4; }

    static readonly Guid ManagerClass = new Guid("B6C292BC-7C88-41EE-8B54-8EC92617E599");
    static readonly Guid Flatbed = new Guid("FB607B1F-43F3-488B-855B-FB703EC342A6");
    static readonly Guid Bmp = new Guid("B96B3CAB-0728-11D3-9D7B-0000F81EF32E");
    static readonly Guid Raw = new Guid("6F120719-F1A8-4E07-9ADE-9B64C63A3DCC");

    [ComImport, Guid("79C07CF1-CBDD-41EE-8EC3-F00080CADA7A"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IManager
    {
        [PreserveSig] int EnumDeviceInfo(int flags, out IntPtr enumerator);
        [PreserveSig] int CreateDevice(int flags, [MarshalAs(UnmanagedType.BStr)] string id, out IItem root);
    }

    [ComImport, Guid("6CBA0075-1287-407D-9B77-CF0E030435CC"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IItem
    {
        [PreserveSig] int CreateChildItem(int flags, int creation, [MarshalAs(UnmanagedType.BStr)] string name, out IItem child);
        [PreserveSig] int DeleteItem(int flags);
        [PreserveSig] int EnumChildItems(ref Guid category, out IItems items);
    }

    [ComImport, Guid("59970AF4-CD0D-44D9-AB24-52295630E582"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IItems
    {
        [PreserveSig] int Next(uint count, out IItem item, out uint fetched);
    }

    [StructLayout(LayoutKind.Sequential)]
    struct Spec
    {
        public int Kind;
        public IntPtr Id;
        public Spec(int id) { Kind = 1; Id = new IntPtr(id); }
    }

    [StructLayout(LayoutKind.Sequential)]
    struct Variant
    {
        public ushort Type, Reserved1, Reserved2, Reserved3;
        public IntPtr Value, ArrayData;
        public Variant(ushort type, IntPtr value) : this() { Type = type; Value = value; }
    }

    [ComImport, Guid("98B5E8A0-29CC-491A-AAC0-E6DB4FDCCEB6"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IProperties
    {
        [PreserveSig] int ReadMultiple(uint count,
            [In, MarshalAs(UnmanagedType.LPArray, SizeParamIndex = 0)] Spec[] specs,
            [Out, MarshalAs(UnmanagedType.LPArray, SizeParamIndex = 0)] Variant[] variants);
        [PreserveSig] int WriteMultiple(uint count,
            [In, MarshalAs(UnmanagedType.LPArray, SizeParamIndex = 0)] Spec[] specs,
            [In, MarshalAs(UnmanagedType.LPArray, SizeParamIndex = 0)] Variant[] variants, uint first);
    }

    [StructLayout(LayoutKind.Sequential)]
    struct FormatInfo { public Guid Format; public int Tymed; }

    [ComImport, Guid("81BEFC5B-656D-44F1-B24C-D41D51B4DC81"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IFormats
    {
        [PreserveSig] int Next(uint count, out FormatInfo info, out uint fetched);
    }

    [ComImport, Guid("C39D6942-2F4E-4D04-92FE-4EF4D3A1DE5A"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface ITransfer
    {
        [PreserveSig] int Download(int flags, ITransferCallback callback);
        [PreserveSig] int Upload(int flags, IStream source, ITransferCallback callback);
        [PreserveSig] int Cancel();
        [PreserveSig] int EnumWIA_FORMAT_INFO(out IFormats formats);
    }

    [ComVisible(true), Guid("27D4EAAF-28A6-4CA5-9AAB-E678168B9527"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface ITransferCallback
    {
        [PreserveSig] int TransferCallback(int flags, IntPtr parameters);
        [PreserveSig] int GetNextStream(int flags, [MarshalAs(UnmanagedType.BStr)] string name,
            [MarshalAs(UnmanagedType.BStr)] string fullName, out IStream stream);
    }

    [ComVisible(true), ClassInterface(ClassInterfaceType.None)]
    public sealed class Destination : ITransferCallback, IDisposable
    {
        IStream stream;
        readonly bool cancelDuringEncoding;
        readonly bool skipItem;
        public int CancelPercent { get; private set; }
        public int EndOfTransfers { get; private set; }
        public int EncodingStatuses { get; private set; }
        public long MaxEncodingBytes { get; private set; }
        public int EndOfStreams { get; private set; }
        public long EndOfStreamBytes { get; private set; }
        public int StreamRequests { get; private set; }
        public long MaxReportedBytes { get; private set; }

        public Destination() : this(false) { }
        public Destination(bool cancelDuringEncoding) : this(cancelDuringEncoding, false) { }
        public Destination(bool cancelDuringEncoding, bool skipItem)
        {
            this.cancelDuringEncoding = cancelDuringEncoding;
            this.skipItem = skipItem;
        }

        public int TransferCallback(int flags, IntPtr parameters)
        {
            if (parameters == IntPtr.Zero) return unchecked((int)0x80070057);
            int message = Marshal.ReadInt32(parameters, 0);
            int percent = Marshal.ReadInt32(parameters, 4);
            long bytes = Marshal.ReadInt64(parameters, 8);
            int error = Marshal.ReadInt32(parameters, 16);
            if (bytes < 0) return unchecked((int)0x80004005);
            MaxReportedBytes = Math.Max(MaxReportedBytes, bytes);
            if (message == 1 && percent > 0)
            {
                EncodingStatuses++;
                MaxEncodingBytes = Math.Max(MaxEncodingBytes, bytes);
                if (error >= 0 && cancelDuringEncoding && CancelPercent == 0 && stream != null && percent < 100)
                {
                    CancelPercent = percent;
                    return 1;
                }
            }
            if (message == 2)
            {
                EndOfStreams++;
                EndOfStreamBytes = bytes;
            }
            if (message == 3) EndOfTransfers++;
            return Math.Min(0, error);
        }

        public int GetNextStream(int flags, string name, string fullName, out IStream destination)
        {
            destination = null;
            StreamRequests++;
            if (skipItem) return 0x00210009; // WIA_STATUS_SKIP_ITEM
            if (stream != null) return unchecked((int)0x80004005);
            return CreateDestination(out destination);
        }

        int CreateDestination(out IStream destination)
        {
            int hr = CreateStreamOnHGlobal(IntPtr.Zero, true, out destination);
            if (hr == 0) stream = destination;
            return hr;
        }

        long StreamLength()
        {
            Require(stream != null, "WIA did not supply a RAW stream");
            STATSTG stat;
            stream.Stat(out stat, 1);
            return stat.cbSize;
        }

        public CancelCapture ReadCancellation(int result)
        {
            Require(result == 1 && CancelPercent > 0 && MaxEncodingBytes == 0 && EndOfStreamBytes == 0 && EndOfTransfers == 1,
                "WIA did not acknowledge cancellation during buffered encoding");
            long bytes = StreamLength();
            Require(bytes == 0, "Cancelled WIA download wrote to the application stream");
            return new CancelCapture { Result = result, Percent = CancelPercent, Bytes = bytes, EndOfTransfers = EndOfTransfers };
        }

        public SkipCapture ReadSkip(int result)
        {
            Require(result == 0 && StreamRequests == 1 && stream == null &&
                    EncodingStatuses == 0 && MaxReportedBytes == 0 && EndOfTransfers == 1,
                "WIA did not complete the skipped item without a data stream");
            return new SkipCapture { Result = result, StreamRequests = StreamRequests,
                ReportedBytes = MaxReportedBytes, EncodingStatuses = EncodingStatuses, EndOfTransfers = EndOfTransfers };
        }

        public byte[] ReadPage() { return ReadPage(PageBytes); }

        public byte[] ReadPage(int expectedBytes)
        {
            Require(StreamLength() == expectedBytes, "Unexpected RAW stream length");
            byte[] page = new byte[expectedBytes];
            IntPtr count = Marshal.AllocCoTaskMem(4);
            try
            {
                stream.Seek(0, 0, IntPtr.Zero);
                Marshal.WriteInt32(count, 0);
                stream.Read(page, page.Length, count);
                Require(Marshal.ReadInt32(count) == page.Length, "Short RAW stream read");
                return page;
            }
            finally { Marshal.FreeCoTaskMem(count); }
        }

        public void Dispose() { Release(stream); stream = null; }
    }

    public sealed class CancelCapture
    {
        public int Result { get; internal set; }
        public int Percent { get; internal set; }
        public long Bytes { get; internal set; }
        public int EndOfTransfers { get; internal set; }
    }

    public sealed class SkipCapture
    {
        public int Result { get; internal set; }
        public int StreamRequests { get; internal set; }
        public long ReportedBytes { get; internal set; }
        public int EncodingStatuses { get; internal set; }
        public int EndOfTransfers { get; internal set; }
    }

    public sealed class ToneCapture
    {
        public byte[] Page { get; internal set; }
        public int EncodingStatuses { get; internal set; }
        public long MaxEncodingBytes { get; internal set; }
        public int EndOfStreams { get; internal set; }
        public long EndOfStreamBytes { get; internal set; }
        public int EndOfTransfers { get; internal set; }
        public CancelCapture Cancellation { get; internal set; }
        public SkipCapture Skipped { get; internal set; }
    }

    [DllImport("ole32.dll", ExactSpelling = true)]
    static extern int CoCreateInstance(ref Guid clsid, IntPtr outer, uint context, ref Guid iid, out IManager manager);
    [DllImport("ole32.dll", ExactSpelling = true)]
    static extern int PropVariantClear(ref Variant variant);
    [DllImport("ole32.dll", ExactSpelling = true)]
    static extern int CreateStreamOnHGlobal(IntPtr memory, [MarshalAs(UnmanagedType.Bool)] bool deleteOnRelease, out IStream stream);

    static void Require(bool valid, string message)
    {
        if (!valid) throw new InvalidDataException(message);
    }

    static void Check(int result, string operation)
    {
        if (result != 0) throw new COMException(operation + " failed", result);
    }

    static void Release(object value)
    {
        if (value != null) Marshal.ReleaseComObject(value);
    }

    static void WriteFormat(IProperties properties, Guid format)
    {
        IntPtr guid = Marshal.AllocCoTaskMem(16);
        try
        {
            Marshal.StructureToPtr(format, guid, false);
            Check(properties.WriteMultiple(1, new[] {new Spec(0x100a)}, new[] {new Variant(72, guid)}, 2), "Set WIA format");
        }
        finally { Marshal.FreeCoTaskMem(guid); }
    }

    static void WriteLongs(IProperties properties, int[] ids, int[] values)
    {
        Spec[] specs = Array.ConvertAll(ids, id => new Spec(id));
        Variant[] variants = Array.ConvertAll(values, value => new Variant(3, new IntPtr(value)));
        Check(properties.WriteMultiple((uint)ids.Length, specs, variants, 2), "Set WIA scan properties");
    }

    static void VerifyProperties(IProperties properties, Guid format, int datatype, int? contrast = null, int depth = 24)
    {
        int[] ids = {0x100a, 0x1007, 0x1008, 0x100d, 0x1011, 0x1014, 0x101b, 0x1020,
            0x1803, 0x1804, 0x1805, 0x1806, 0x1807, 0x1808, 0x180d, 0x100b};
        int channels = depth == 24 ? 3 : 1;
        int[] expected = {0, datatype, depth, channels, RowBytes(depth), 0, 0, 0, 75, 75, 0, 0, 75, 75, 0, 0};
        if (contrast.HasValue)
        {
            Array.Resize(ref ids, 18);
            Array.Resize(ref expected, 18);
            ids[16] = 0x180a;
            ids[17] = 0x180b;
            expected[17] = contrast.Value;
        }
        Variant[] values = new Variant[ids.Length];
        try
        {
            Check(properties.ReadMultiple((uint)ids.Length, Array.ConvertAll(ids, id => new Spec(id)), values),
                "Read WIA scan properties");
            Require(values[0].Type == 72 && values[0].Value != IntPtr.Zero &&
                (Guid)Marshal.PtrToStructure(values[0].Value, typeof(Guid)) == format, "Wrong WIA format");
            for (int i = 1; i < ids.Length; i++)
            {
                if (i == 6 || i == 7) continue;
                Require(values[i].Type == 3 && unchecked((int)values[i].Value.ToInt64()) == expected[i],
                    "Unexpected WIA property " + ids[i]);
            }
            Require(values[6].Type == 8 && values[6].Value != IntPtr.Zero &&
                Marshal.PtrToStringBSTR(values[6].Value) == (format == Raw ? "" : "BMP"), "Wrong WIA extension");
            Require(values[7].Type == 0x1011 && unchecked((uint)values[7].Value.ToInt64()) == channels &&
                values[7].ArrayData != IntPtr.Zero, "Wrong WIA channel vector");
            for (int i = 0; i < channels; i++)
                Require(Marshal.ReadByte(values[7].ArrayData, i) == depth / channels, "Wrong WIA channel depth");
        }
        finally
        {
            for (int i = 0; i < values.Length; i++) PropVariantClear(ref values[i]);
        }
    }

    static void VerifyFormats(ITransfer transfer)
    {
        IFormats formats;
        Check(transfer.EnumWIA_FORMAT_INFO(out formats), "Enumerate WIA formats");
        try
        {
            for (int i = 0; i < 2; i++)
            {
                FormatInfo info;
                uint fetched;
                Check(formats.Next(1, out info, out fetched), "Read WIA format");
                Require(fetched == 1 && info.Tymed == 2 && info.Format == (i == 0 ? Bmp : Raw), "Unexpected WIA format entry");
            }
            FormatInfo extra;
            uint remaining;
            Require(formats.Next(1, out extra, out remaining) == 1 && remaining == 0, "Unexpected extra WIA format");
        }
        finally { Release(formats); }
    }

    public static void VerifyPage(byte[] page) { VerifyPage(page, 24); }

    public static void VerifyPage(byte[] page, int depth)
    {
        Require(depth == 1 || depth == 8 || depth == 24, "Unsupported RAW depth");
        int stride = RowBytes(depth), samples = (75 * depth + 7) / 8;
        bool color = depth == 24;
        Require(page != null && page.Length == 80 + stride * 75, "Wrong RAW page length");
        uint[] header = {0x57415257, 0x10000, 80, 75, 75, 75, 75, (uint)stride, (uint)depth,
            color ? 3u : 1u, color ? 7u : 2u, color ? 0x00080808u : (uint)depth,
            0, 0, 0, 1, 80, (uint)(stride * 75), 0, 0};
        for (int i = 0; i < header.Length; i++)
            Require(BitConverter.ToUInt32(page, i * 4) == header[i], "Unexpected RAW header field " + i);
        for (int y = 0; y < 75; y++)
        {
            int offset = 80 + y * stride;
            if (depth == 1) Require((page[offset + samples - 1] & 0x1f) == 0, "Nonzero RAW unused bits");
            for (int pad = samples; pad < stride; pad++)
                Require(page[offset + pad] == 0, "Nonzero RAW row padding");
        }
    }

    public static void VerifyTone(byte[] page, int encodingStatuses, long maxEncodingBytes, int endOfStreams, long endOfStreamBytes)
    {
        VerifyPage(page);
        VerifyBufferedTransfer(encodingStatuses, maxEncodingBytes, endOfStreams, endOfStreamBytes);
        for (int y = 0; y < 75; y++)
            for (int sample = 0; sample < 225; sample++)
            {
                int value = page[80 + y * 228 + sample];
                // Contrast -1000 maps every input sample to mid-gray, with rounding allowance.
                Require(value >= 126 && value <= 129, "RAW sample outside the expected low-contrast range");
            }
    }

    static void VerifyBufferedTransfer(int statuses, long statusBytes, int streams, long streamBytes)
    {
        Require(statuses > 0 && statusBytes == 0 && streams == 1 && streamBytes == PageBytes,
            "Expected the WIA filter to hold encoded bytes until END_OF_STREAM");
    }

    public static byte[] Capture(string deviceId) { return CaptureCore(deviceId, false, false).Page; }
    public static ToneCapture CaptureTone(string deviceId) { return CaptureCore(deviceId, true, false); }
    public static ToneCapture CaptureAfterCancellation(string deviceId) { return CaptureCore(deviceId, false, true); }
    public static ToneCapture CaptureAfterSkip(string deviceId) { return CaptureCore(deviceId, false, false, true); }

    public static byte[] CaptureGray(string deviceId, int depth)
    {
        Require(depth == 1 || depth == 8, "Expected a grayscale RAW depth of 1 or 8");
        return CaptureCore(deviceId, false, false, false, depth).Page;
    }

    static ToneCapture CaptureCore(string deviceId, bool tone, bool cancel, bool skip = false, int depth = 24)
    {
        Require(!String.IsNullOrEmpty(deviceId), "Missing WIA device ID");
        Require(Marshal.SizeOf(typeof(Spec)) == IntPtr.Size * 2 &&
            Marshal.SizeOf(typeof(Variant)) == 8 + IntPtr.Size * 2 && Marshal.SizeOf(typeof(FormatInfo)) == 20,
            "Unsupported WIA interop layout");
        Guid clsid = ManagerClass, iid = typeof(IManager).GUID, category = Flatbed;
        IManager manager = null;
        IItem root = null, bed = null, extra = null;
        IItems children = null;
        try
        {
            Check(CoCreateInstance(ref clsid, IntPtr.Zero, 4, ref iid, out manager), "Open WIA 2 device manager");
            Check(manager.CreateDevice(0, deviceId, out root), "Open WIA scanner");
            Check(root.EnumChildItems(ref category, out children), "Enumerate WIA flatbeds");
            uint fetched;
            Check(children.Next(1, out bed, out fetched), "Open WIA flatbed");
            Require(fetched == 1 && bed != null && children.Next(1, out extra, out fetched) == 1 && fetched == 0,
                "Expected one WIA flatbed");
            IProperties properties = (IProperties)bed;
            ITransfer transfer = (ITransfer)bed;
            VerifyFormats(transfer);
            WriteFormat(properties, Bmp);
            WriteLongs(properties, new[] {0x1803, 0x1804, 0x1805, 0x1806, 0x1807, 0x1808, 0x180d, 0x1007, 0x1008},
                new[] {75, 75, 0, 0, 75, 75, 0, 3, 24});
            VerifyProperties(properties, Bmp, 3);
            WriteFormat(properties, Raw);
            VerifyProperties(properties, Raw, 6);
            int datatype = depth == 24 ? 7 : 2;
            if (tone) WriteLongs(properties, new[] {0x1007, 0x180a, 0x180b}, new[] {7, 0, ToneContrast});
            else WriteLongs(properties, new[] {0x1007}, new[] {datatype});
            if (depth == 1)
            {
                VerifyProperties(properties, Raw, datatype, null, 8);
                WriteLongs(properties, new[] {0x1008}, new[] {1});
            }
            VerifyProperties(properties, Raw, datatype, tone ? (int?)ToneContrast : null, depth);
            CancelCapture cancellation = null;
            SkipCapture skipped = null;
            if (cancel)
            {
                using (Destination callback = new Destination(true))
                    cancellation = callback.ReadCancellation(transfer.Download(0, callback));
                VerifyProperties(properties, Raw, 7);
            }
            if (skip)
            {
                using (Destination callback = new Destination(false, true))
                    skipped = callback.ReadSkip(transfer.Download(0, callback));
                VerifyProperties(properties, Raw, 7);
            }
            ToneCapture capture;
            using (Destination callback = new Destination())
            {
                Check(transfer.Download(0, callback), "Download WIA RAW page");
                capture = new ToneCapture {
                    Page = callback.ReadPage(80 + RowBytes(depth) * 75), EncodingStatuses = callback.EncodingStatuses,
                    MaxEncodingBytes = callback.MaxEncodingBytes, EndOfStreams = callback.EndOfStreams,
                    EndOfStreamBytes = callback.EndOfStreamBytes, EndOfTransfers = callback.EndOfTransfers,
                    Cancellation = cancellation, Skipped = skipped
                };
                if (tone) VerifyTone(capture.Page, capture.EncodingStatuses, capture.MaxEncodingBytes,
                    capture.EndOfStreams, capture.EndOfStreamBytes);
                else VerifyPage(capture.Page, depth);
                if (cancel || skip)
                {
                    VerifyBufferedTransfer(capture.EncodingStatuses, capture.MaxEncodingBytes,
                        capture.EndOfStreams, capture.EndOfStreamBytes);
                    Require(capture.EndOfTransfers == 1, "Expected the recovery download to end once");
                }
            }
            WriteFormat(properties, Bmp);
            if (depth != 24)
            {
                VerifyProperties(properties, Bmp, depth == 1 ? 0 : 2, null, depth);
                WriteLongs(properties, new[] {0x1007, 0x1008}, new[] {3, 24});
            }
            if (tone) WriteLongs(properties, new[] {0x180b}, new[] {0});
            VerifyProperties(properties, Bmp, 3, tone ? (int?)0 : null);
            return capture;
        }
        finally
        {
            Release(extra);
            Release(bed);
            Release(children);
            Release(root);
            Release(manager);
        }
    }
}
