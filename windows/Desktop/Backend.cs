using System.Diagnostics;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;
using System.Windows;
using System.Windows.Controls;

namespace Gleaner;

sealed class Backend(Window owner, string profile, bool mock, bool twain) : IDisposable
{
    public static readonly UTF8Encoding Utf8 = new(false);
    public static readonly string Root = Path.Combine(AppContext.BaseDirectory, "Paper");
    public static readonly string Python = Path.Combine(AppContext.BaseDirectory, "runtime", "python.exe");
    public readonly string Scenario = Path.Combine(profile, "scenario");
    readonly Process process = new();
    public bool Exited => process.HasExited;
    public event Action? Stopped;
    public static ProcessStartInfo Command(string file, params string[] args)
    {
        var start = new ProcessStartInfo(file) {
            WorkingDirectory = Root, UseShellExecute = false, CreateNoWindow = true,
            RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true,
            StandardInputEncoding = Utf8, StandardOutputEncoding = Utf8, StandardErrorEncoding = Utf8
        };
        var env = start.Environment;
        env.Clear();
        foreach (var name in new[] {"SystemRoot","WINDIR","TEMP","TMP","USERPROFILE","APPDATA","LOCALAPPDATA",
                 "PROGRAMDATA","HOMEDRIVE","HOMEPATH","COMSPEC","PROCESSOR_ARCHITECTURE","NUMBER_OF_PROCESSORS"})
            if (Environment.GetEnvironmentVariable(name) is string value) env[name] = value;
        env["PATH"] = string.Join(';', Path.GetDirectoryName(Python), Environment.SystemDirectory,
                                  Path.Combine(Environment.SystemDirectory,"OpenSSH"));
        foreach (var item in args) start.ArgumentList.Add(item);
        return start;
    }

    public async Task<Uri> Start(string home, bool existing)
    {
        var info = Command(Python,"-s","-E","-B","-X","utf8",Path.Combine(Root,"shiti","server.py"),"--desktop","--host-pipe");
        info.Environment["SHITI_HOME"] = home;
        if (existing) info.Environment["SHITI_REQUIRE_HOME"] = "1";
        if (mock)
        {
            info.Environment["SHITI_MOCK_SCANNER"] = "1";
            info.Environment["SHITI_MOCK_STATE"] = Scenario;
        }
        else
        {
            info.Environment["SHITI_ACCOUNT"] = "1";
            info.Environment["SHITI_DESKTOP_BACKUP"] = "1";
            if (twain) info.Environment["SHITI_SCANNER_BACKEND"] = "twain";
        }
        process.StartInfo = info;
        process.Start();
        process.BeginErrorReadLine(); // Drain without retaining private driver or Python diagnostics.
        var ready = new TaskCompletionSource<Uri>(TaskCreationOptions.RunContinuationsAsynchronously);
        _ = ReadHostMessages(ready);
        return await ready.Task.WaitAsync(TimeSpan.FromSeconds(45));
    }

    async Task ReadHostMessages(TaskCompletionSource<Uri> ready)
    {
        try
        {
            while (await process.StandardOutput.ReadLineAsync() is string line)
            {
                if (line.Length is < 1 or > 8192) break;
                if (line[0] == '{' && !ready.Task.IsCompleted)
                {
                    using var doc = JsonDocument.Parse(line);
                    var msg = doc.RootElement;
                    if (!msg.GetProperty("owned").GetBoolean()) throw new IOException("资料库已被其他窗口打开。");
                    int port = msg.GetProperty("port").GetInt32();
                    string token = msg.GetProperty("token").GetString()!;
                    if (port is < 1 or > 65535 || !Regex.IsMatch(token, @"\A[a-zA-Z0-9_-]{43}\z")) break;
                    ready.SetResult(new Uri($"http://127.0.0.1:{port}/#{token}"));
                    continue;
                }
                string answer;
                try { answer = Reply(line); }
                catch { answer = "{}"; }
                await process.StandardInput.WriteLineAsync(answer);
                await process.StandardInput.FlushAsync();
            }
        }
        catch (Exception ex) { ready.TrySetException(ex); }
        finally
        {
            if (!ready.TrySetException(new IOException("本机服务未能启动。"))) Stopped?.Invoke();
        }
    }

    string Reply(string line)
    {
        // This protocol travels exclusively over inherited handles, never through WebView2.
        switch (line)
        {
            case "K":
                var key = ReadSecret("deepseek") ?? Prompt(false);
                return key == null ? "{\"cancelled\":true}" : JsonSerializer.Serialize(new { key });
            case "R":
                return "{\"session\":" + (ReadSecret("session") ?? "null") + "}";
            case "D":
                DeleteSecret("session");
                break;
            default:
                if (!line.StartsWith("W{", StringComparison.Ordinal)) return "{}";
                using (var doc = JsonDocument.Parse(line[1..]))
                    SaveSecret("session",doc.RootElement.GetRawText());
                break;
        }
        return "{\"ok\":true}";
    }

    string? ReadSecret(string name)
    {
        if (mock) return null;
        string file = Path.Combine(profile, name + ".bin");
        if (!File.Exists(file)) return null;
        byte[] data = ProtectedData.Unprotect(File.ReadAllBytes(file), Utf8.GetBytes("Gleaner." + name), DataProtectionScope.CurrentUser);
        try { return Utf8.GetString(data); }
        finally { CryptographicOperations.ZeroMemory(data); }
    }

    void SaveSecret(string name, string value)
    {
        if (mock) throw new InvalidOperationException();
        byte[] raw = Utf8.GetBytes(value);
        try
        {
            var encrypted = ProtectedData.Protect(raw, Utf8.GetBytes("Gleaner." + name), DataProtectionScope.CurrentUser);
            AtomicWrite(Path.Combine(profile,name+".bin"), encrypted);
        }
        finally { CryptographicOperations.ZeroMemory(raw); }
    }

    public static void AtomicWrite(string target, byte[] content)
    {
        var temp = target + "." + Guid.NewGuid().ToString("N");
        try
        {
            using (var file = new FileStream(temp, FileMode.CreateNew, FileAccess.Write, FileShare.None))
            {
                file.Write(content);
                file.Flush(true);
            }
            File.Move(temp, target, true);
        }
        finally { File.Delete(temp); }
    }

    void DeleteSecret(string name)
    {
        if (!mock) File.Delete(Path.Combine(profile,name+".bin"));
    }

    string? Prompt(bool permanent)
    {
        if (mock) return null;
        var panel = new StackPanel { Margin = new Thickness(22) };
        var dialog = new Window { Owner=owner, Title="拾题 · DeepSeek API Key", Content=panel, Width=430,
            SizeToContent=SizeToContent.Height, WindowStartupLocation=WindowStartupLocation.CenterOwner,
            ResizeMode=ResizeMode.NoResize, ShowInTaskbar=false };
        var field = new PasswordBox { Margin = new Thickness(0,14,0,16), Padding=new Thickness(6), MaxLength=1024 };
        panel.Children.Add(new TextBlock { Text=permanent ? "仅为此 Windows 用户加密保存，识别时自动使用。" :
            "本次使用，不保存。确认后会将已核对的正文发送给 DeepSeek。", TextWrapping=TextWrapping.Wrap });
        panel.Children.Add(field);
        var buttons = new StackPanel { Orientation=Orientation.Horizontal, HorizontalAlignment=HorizontalAlignment.Right };
        var submit = new Button { IsDefault=true, Content=permanent?"保存":"开始识别", Padding=new Thickness(18,5,18,5) };
        submit.Click += (_,_) =>
        {
            if (Regex.IsMatch(field.Password.Trim(), @"\A[!-~]+\z")) dialog.DialogResult=true;
            else MessageBox.Show(dialog,"请填写有效的 API Key。");
        };
        buttons.Children.Add(new Button { IsCancel=true, Content="取消", Padding=new Thickness(18,5,18,5), Margin=new Thickness(0,0,10,0) });
        buttons.Children.Add(submit);
        panel.Children.Add(buttons);
        dialog.Loaded += (_,_) => field.Focus();
        return dialog.ShowDialog()==true ? field.Password.Trim() : null;
    }

    public (string State, string Notice) ManageKey(string action)
    {
        if (mock) return ("empty",action=="keyStatus"?"":"模拟模式不会读取或保存凭据。");
        try
        {
            string message="";
            if (action=="keyEdit" && Prompt(true) is string key)
            {
                SaveSecret("deepseek", key);
                message="API Key 已加密保存";
            }
            else if (action=="keyDelete" && MessageBox.Show(owner,"删除本机保存的 API Key？","拾题",
                     MessageBoxButton.YesNo, MessageBoxImage.Question, MessageBoxResult.No)==MessageBoxResult.Yes)
            {
                DeleteSecret("deepseek");
                message="已删除 API Key";
            }
            return (ReadSecret("deepseek")==null?"empty":"saved",message);
        }
        catch { return ("error","无法访问 Windows 凭据，请检查本机用户和目录权限。"); }
    }

    public async Task WaitForExit() => await process.WaitForExitAsync().WaitAsync(TimeSpan.FromSeconds(60));
    public void Dispose() => process.Dispose();
}
