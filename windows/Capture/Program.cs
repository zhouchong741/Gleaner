using System.Collections.Concurrent;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using Windows.Devices.Enumeration;
using Windows.Devices.Scanners;
using Windows.Foundation;
using Windows.Storage;

// Driver interactions are isolated from both the desktop UI and the library writer.
// Do not send PnP identifiers, device URIs or driver diagnostics to the page.
record Endpoint(string id, string name, string transport);
record Device(string SystemId, Endpoint Info);

class Program
{
    static readonly ConcurrentDictionary<string, Device> Devices = new();
    static readonly string[] Properties = [
        "System.Devices.DeviceInstanceId", "System.Devices.Parent",
        "System.Devices.BusTypeGuid", "System.Devices.IsNetworkDevice",
        "System.Devices.Connected", "System.Devices.Present"
    ];
    static bool watching;
    static void Send(object value, string prefix = "") => Console.WriteLine(prefix + JsonSerializer.Serialize(value));
    static void Event(string action) => Console.WriteLine("scan:" + action);

    static void Remove(string systemId)
    {
        if (Devices.TryRemove(systemId, out var old) && watching)
            Send(new { item = old.Info, present = false });
    }

    static void Update(DeviceInformation d)
    {
        object? Prop(string key) => d.Properties.GetValueOrDefault("System.Devices." + key);
        if (!d.IsEnabled || Prop("Present") is false || Prop("Connected") is false)
        {
            Remove(d.Id);
            return;
        }
        string origin = $"{d.Id} {Prop("DeviceInstanceId")} {Prop("Parent")} {Prop("BusTypeGuid")}".ToUpperInvariant();
        string transport = Prop("IsNetworkDevice") is true || origin.Contains("WSD") ||
            origin.Contains("TCPIP") || origin.Contains("ESCL") ? "network" :
            origin.Contains(@"USB\") || origin.Contains("USB#") || origin.Contains("9D7DEBBC-C85D-11D1-9EB4-006008C3A19A") ? "usb" : "local";
        // Connection ID, not display name. One multifunction device can have two drivers.
        var hash = SHA256.HashData(Encoding.UTF8.GetBytes("wia:" + d.Id.ToUpperInvariant()));
        var info = new Endpoint(Convert.ToHexStringLower(hash), d.Name, transport);
        if (Devices.TryGetValue(d.Id, out var previous) && previous.Info == info) return;
        Remove(d.Id);
        Devices[d.Id] = new Device(d.Id, info);
        if (watching) Send(new { item = info, present = true });
    }

    static async Task<int> Capture(Device d, bool check)
    {
        if (!check) Event("found");
        var scanner = await ImageScanner.FromIdAsync(d.SystemId);
        if (scanner == null || !string.Equals(scanner.DeviceId, d.SystemId, StringComparison.OrdinalIgnoreCase)) return 2;
        if (!check) Event("open");
        if (!scanner.IsScanSourceSupported(ImageScannerScanSource.Flatbed)) return 6;
        var f = scanner.FlatbedConfiguration;
        if (!f.IsColorModeSupported(ImageScannerColorMode.Color)) return 7;
        f.ColorMode = ImageScannerColorMode.Color;
        if (f.ColorMode != ImageScannerColorMode.Color) return 7;
        if (f.AutoCroppingMode != ImageScannerAutoCroppingMode.Disabled)
            f.AutoCroppingMode = ImageScannerAutoCroppingMode.Disabled;
        var area = f.MaxScanArea;
        f.SelectedScanRegion = new Rect(0, 0, area.Width, area.Height);
        var formats = new[] { ImageScannerFormat.Tiff, ImageScannerFormat.Png, ImageScannerFormat.Jpeg };
        if (!formats.Any(f.IsFormatSupported)) return 5;
        f.Format = formats.First(f.IsFormatSupported);
        int dpi = 0;
        var min = Math.Max(f.MinResolution.DpiX, f.MinResolution.DpiY);
        var max = Math.Min(f.MaxResolution.DpiX, f.MaxResolution.DpiY);
        if (min > max) return 3;
        foreach (var requested in new[] {300, 250, 200, 150, 100, 75})
        {
            var resolution = Math.Clamp((float)requested, min, max);
            f.DesiredResolution = new ImageScannerResolution { DpiX = resolution, DpiY = resolution };
            var actual = f.ActualResolution;
            var width = Math.Ceiling(area.Width * actual.DpiX);
            var height = Math.Ceiling(area.Height * actual.DpiY);
            if (width > 0 && height > 0 && width <= 12000 && height <= 12000 && width * height <= 45000000
                && actual.DpiX == actual.DpiY)
            {
                dpi = (int)Math.Round(actual.DpiX);
                break;
            }
        }
        if (dpi <= 0) return 3;
        // WinRT color mode has no bit-depth control. Report the RGB working depth.
        Send(new { d.Info.id, d.Info.name, d.Info.transport, dpi, depth = 8 }, check ? "" : "scan:settings:");
        if (check) return 0;
        var folder = await StorageFolder.GetFolderFromPathAsync(Path.GetFullPath("originals"));
        Event("started");
        using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(100));
        var op = scanner.ScanFilesToFolderAsync(ImageScannerScanSource.Flatbed, folder);
        op.Progress = (_, percent) => { if (percent is > 0 and <= 100) Event(percent.ToString()); };
        var result = await op.AsTask(timeout.Token);
        if (result.ScannedFiles.Count != 1) return 5;
        Event("received");
        return 0;
    }

    static async Task<int> Main(string[] args)
    {
        if (args.Length < 1 || args[0] is not ("--watch" or "--list" or "--scan" or "--check")) return 64;
        string? target = args.ElementAtOrDefault(1);
        watching = args[0] == "--watch";
        bool listing = args[0] == "--list";
        if (!watching && !listing && target?.Length != 64) return 64;
        Console.OutputEncoding = new UTF8Encoding(false);
        try
        {
            var known = new Dictionary<string, DeviceInformation>();
            var watcher = DeviceInformation.CreateWatcher(ImageScanner.GetDeviceSelector(), Properties);
            watcher.Added += (_, d) => { lock (known) { known[d.Id] = d; Update(d); } };
            watcher.Removed += (_, change) => { lock (known) { known.Remove(change.Id); Remove(change.Id); } };
            watcher.Updated += (_, change) =>
            {
                lock (known)
                    if (known.TryGetValue(change.Id, out var d)) { d.Update(change); Update(d); }
            };
            watcher.Start();
            if (watching)
            {
                // EOF from the desktop (including an unexpected exit) releases the watcher.
                await Task.Run(Console.ReadLine);
                watcher.Stop();
                return 0;
            }
            var clock = System.Diagnostics.Stopwatch.StartNew();
            long? found = null;
            while (clock.ElapsedMilliseconds < (listing ? 4000 : 15000))
            {
                var match = Devices.Values.FirstOrDefault(d => target == null || d.Info.id == target);
                if (match != null)
                {
                    if (!listing) { watcher.Stop(); return await Capture(match, args[0] == "--check"); }
                    found ??= clock.ElapsedMilliseconds;
                    if (clock.ElapsedMilliseconds - found >= 300) break;
                }
                else found = null;
                await Task.Delay(30);
            }
            watcher.Stop();
            if (!listing) return 1;
            Send(Devices.Values.Select(d => d.Info).ToArray());
            return 0;
        }
        catch (OperationCanceledException) { return 4; }
        catch (UnauthorizedAccessException) { return 2; }
        catch (Exception e)
        {
            Console.Error.WriteLine($"WIA HRESULT 0x{e.HResult:X8}");
            return (uint)e.HResult switch
            {
                0x80210005 or 0x80210006 => 1,
                0x8021000A or 0x8021000D => 8,
                _ => 5
            };
        }
    }
}
