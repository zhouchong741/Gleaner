using System.Diagnostics;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.Wpf;
using Microsoft.Win32;

namespace Gleaner;

record Scanner(string id,string name,string transport)
{
    public bool Valid() => id != null && Regex.IsMatch(id, @"\A[a-f0-9]{64}\z") &&
        name is { Length: >0 and <=128 } && transport is "usb" or "network" or "local";
}

partial class Desktop : Window
{
    [STAThread]
    public static int Main(string[] args)
    {
        bool mock = args.Contains("--mock"), twain = args.Contains("--twain");
        using var mutex = new Mutex(true, @"Local\Gleaner-" + (mock?"QA":"Windows"), out bool first);
        if (!first) { MessageBox.Show("拾题已打开，请从任务栏切换到原窗口。","拾题"); return 1; }
        var app = new Application();
        var folder = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Gleaner");
        if (mock) folder = Path.Combine(folder, "QA");
        if (args.Contains("--smoke") && mock) folder = Directory.CreateTempSubdirectory("Gleaner-QA-").FullName;
        try { return app.Run(new Desktop(folder, mock, twain, args.Contains("--smoke") && mock)); }
        catch { if (!args.Contains("--smoke")) MessageBox.Show("启动失败，请检查应用文件、Windows 用户目录和 WebView2。","拾题"); return 1; }
    }

    readonly WebView2 web = new();
    readonly Grid views = new();
    readonly string profile;
    readonly bool mock, twain, smoke;
    Backend? backend;
    Process? watcher;
    string home;
    string? origin;
    bool closing, ready, outputBusy, allowClose;
    int smokeStage=10;
    readonly Dictionary<string,TaskCompletionSource<string>> replies = [];
    CoreWebView2 Core => web.CoreWebView2;
    string SelectedPath => Path.Combine(profile, "library.txt");
    string DevicePath => Path.Combine(profile, "device-" + Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(home))) + ".json");

    Desktop(string folder, bool mock, bool twain, bool smoke)
    {
        profile=folder;
        this.mock=mock;
        this.twain=twain;
        this.smoke=smoke;
        Directory.CreateDirectory(profile);
        home = File.Exists(SelectedPath) && !mock ? File.ReadAllText(SelectedPath) : Path.Combine(profile, "Library");
        Title="拾题" + (mock?" · 模拟测试":twain?" · TWAIN":"");
        Width=1320; Height=880; MinWidth=820; MinHeight=600;
        MaxHeight=SystemParameters.WorkArea.Height;
        MaxWidth=SystemParameters.WorkArea.Width;
        WindowStartupLocation=WindowStartupLocation.CenterScreen;
        WindowState=WindowState.Normal;
        var root = new DockPanel();
        var menu = new Menu();
        DockPanel.SetDock(menu,Dock.Top);
        root.Children.Add(menu);
        root.Children.Add(views);
        views.Children.Add(web);
        Content=root;
        void Group(string label, params (string Title,string Action,string Hotkey)[] entries)
        {
            var group = new MenuItem {Header=label};
            menu.Items.Add(group);
            foreach (var (text,action,shortcut) in entries)
            {
                var item = new MenuItem {Header=text,InputGestureText=shortcut};
                item.Click += async (_,_) => await Command(action);
                group.Items.Add(item);
            }
        }
        Group("文件",("新建试卷","scan","Ctrl+N"),("导入扫描图片…","open","Ctrl+O"),("添加原卷…","addPDF",""),
            ("导出 PDF…","pdf","Ctrl+S"),("直接打印…","print","Ctrl+P"),("退出拾题","quit","Ctrl+Q"));
        Group("编辑",("搜索","find","Ctrl+F"),("系统设置","settings","Ctrl+,"),("设置 API Key…","keyEdit",""));
        Group("导航",("首页","home","Ctrl+1"),("扫描试卷","scan","Ctrl+2"),("校对错题","spark","Ctrl+3"),
            ("试卷管理","papers","Ctrl+4"),("错题本","book","Ctrl+5"),("智能组卷","quiz","Ctrl+6"),
            ("复习计划","date","Ctrl+7"),("学情分析","chart","Ctrl+8"));
        Group("帮助",("使用说明","help","F1"),("关于拾题","about",""));
        if (mock) Group("模拟设备",("USB 和局域网","mock-normal",""),("仅 USB","mock-usb",""),
            ("仅局域网","mock-network",""),("断开全部","mock-empty",""),("设备占用","mock-busy",""),
            ("扫描超时","mock-timeout",""),("传输中断","mock-interrupted",""),("损坏图片","mock-damaged",""),
            ("无百分比","mock-no-progress",""));
        Loaded += async (_,_) => await Initialize();
        Closing += (_,e) =>
        {
            if (allowClose) return;
            e.Cancel=true;
            Dispatcher.InvokeAsync(async () => await CloseApp(false));
        };
        Closed += (_,_) => { StopWatching(); backend?.Dispose(); web.Dispose(); };
    }

    async Task Initialize()
    {
        try
        {
            var environment = await CoreWebView2Environment.CreateAsync(null,Path.Combine(profile,"WebView2"));
            await web.EnsureCoreWebView2Async(environment);
            smokeStage=11;
            Core.Settings.AreDevToolsEnabled=false;
            Core.Settings.AreHostObjectsAllowed=false;
            Core.Settings.IsPasswordAutosaveEnabled=false;
            Core.Settings.IsGeneralAutofillEnabled=false;
            Core.Settings.AreBrowserAcceleratorKeysEnabled=false;
            Core.Settings.IsZoomControlEnabled=false;
            Core.Settings.AreDefaultContextMenusEnabled=false;
            Core.Settings.IsStatusBarEnabled=false;
            Core.NavigationStarting += (_,e) => e.Cancel = !Allowed(e.Uri) || ready;
            Core.NewWindowRequested += (_,e) => e.Handled=true;
            Core.DownloadStarting += (_,e) => e.Cancel=true;
            Core.PermissionRequested += (_,e) => e.State=CoreWebView2PermissionState.Deny;
            Core.WebMessageReceived += Message;
            Core.ProcessFailed += (_,_) => Fail("页面进程已停止，请重新打开拾题。");
            Core.NavigationCompleted += (_,e) => { if (!e.IsSuccess && !ready && !closing) Fail("无法载入本机页面。"); };
            await Core.AddScriptToExecuteOnDocumentCreatedAsync("""
                if(window===top)window.addEventListener('keydown',e=>{
                  if(e.altKey||e.isComposing||e.repeat)return;
                  const key=e.key.toLowerCase();
                  const cmd=key==='f1'?'help':e.ctrlKey&&!e.shiftKey&&
                    ({n:'scan',o:'open',s:'pdf',p:'print',f:'find',',':'settings',w:'close',q:'quit',
                    1:'home',2:'scan',3:'spark',4:'papers',5:'book',6:'quiz',7:'date',8:'chart'})[key];
                  if(cmd){e.preventDefault();window.chrome.webview.postMessage({action:'command',cmd})}
                },true)
                """);
            if (mock) Backend.AtomicWrite(Path.Combine(profile,"scenario"),Backend.Utf8.GetBytes("normal"));
            smokeStage=12;
            await Start(home,File.Exists(SelectedPath) && !mock, locate:true);
        }
        catch { Fail("无法启动。请检查 WebView2、Python 运行环境以及资料目录是否可用。"); }
    }

    bool Allowed(string source) => origin != null && Uri.TryCreate(source,UriKind.Absolute,out var u) &&
        u.GetLeftPart(UriPartial.Authority)==origin && u.AbsolutePath=="/" && u.Query=="" && u.UserInfo=="";

    void Fail(string reason)
    {
        if (allowClose) return;
        allowClose=true;
        if (!smoke) MessageBox.Show(this,reason,"拾题",MessageBoxButton.OK,MessageBoxImage.Error);
        Application.Current.Shutdown(smoke ? smokeStage : 1);
    }

    static bool InsideApp(string path) => Path.GetFullPath(path).StartsWith(
        Path.TrimEndingDirectorySeparator(AppContext.BaseDirectory)+Path.DirectorySeparatorChar,
        StringComparison.OrdinalIgnoreCase);

    async Task Start(string folder, bool existing, bool locate=false)
    {
        ready=false;
        origin=null;
        while (existing)
        {
            try
            {
                if (!Path.IsPathFullyQualified(folder) || !Directory.Exists(folder) || InsideApp(folder))
                    throw new IOException("资料目录已移动。");
                await Worker("storage.py",["launch",folder]);
                break;
            }
            catch (IOException) when (locate && !mock)
            {
                // Never replace the saved location until the new service and page are both ready.
                if (MessageBox.Show(this,"上次使用的资料库已移动或无法打开。要重新选择已有资料库吗？","拾题",
                        MessageBoxButton.OKCancel,MessageBoxImage.Question)==MessageBoxResult.OK)
                {
                    var picker=new OpenFolderDialog {Title="选择已有的拾题资料库"};
                    if (picker.ShowDialog(this)==true) { folder=picker.FolderName; continue; }
                }
                allowClose=true;
                Close();
                return;
            }
        }
        home=folder;
        backend = new Backend(this,profile,mock,twain);
        var current = backend;
        var uri = await current.Start(home,existing);
        current.Stopped += () => { if (!closing && backend==current) Fail("本机服务已停止，请重新打开。"); };
        origin=uri.GetLeftPart(UriPartial.Authority);
        closing=false;
        smokeStage=13;
        Core.Navigate(uri.AbsoluteUri);
        _ = WatchStartup(current);
    }

    async Task WatchStartup(Backend current)
    {
        await Task.Delay(smoke ? 120000 : 45000);
        if (backend==current && !ready && !closing) Fail("未能打开资料库，原有目录已保留。");
    }

    static string Json(object? value) => JsonSerializer.Serialize(value);
    async Task Run(string code)
    {
        if (!Allowed(Core.Source)) throw new InvalidOperationException();
        await Core.ExecuteScriptAsync(code);
    }

    async Task<string> Evaluate(string expression, int seconds=40)
    {
        var id=Guid.NewGuid().ToString("N");
        var response=new TaskCompletionSource<string>(TaskCreationOptions.RunContinuationsAsynchronously);
        replies.Add(id,response);
        try
        {
            await Run("Promise.resolve().then(async()=>("+expression+")).catch(()=>'error').then(value=>"+
                      "window.chrome.webview.postMessage({action:'reply',id:'"+id+"',value}))");
            return await response.Task.WaitAsync(TimeSpan.FromSeconds(seconds));
        }
        finally { replies.Remove(id); }
    }

    async void Message(object? sender, CoreWebView2WebMessageReceivedEventArgs e)
    {
        if (!Allowed(e.Source) || !Allowed(Core.Source)) return;
        try
        {
            using var doc=JsonDocument.Parse(e.WebMessageAsJson);
            var msg=doc.RootElement;
            var action=msg.GetProperty("action").GetString();
            if (action=="reply")
            {
                if (replies.TryGetValue(msg.GetProperty("id").GetString()!,out var reply))
                    reply.TrySetResult(msg.GetProperty("value").GetString()!);
                return;
            }
            if (closing || backend==null) return;
            if (action is "ready" or "recoveryReady" && !ready)
            {
                smokeStage=14;
                ready=true;
                if (!mock && !string.Equals(home,Path.Combine(profile,"Library"),StringComparison.OrdinalIgnoreCase))
                    Backend.AtomicWrite(SelectedPath,Backend.Utf8.GetBytes(home));
                else if (!mock) File.Delete(SelectedPath);
                Scanner? selection=null;
                if (File.Exists(DevicePath))
                {
                    try { selection=JsonSerializer.Deserialize<Scanner>(File.ReadAllBytes(DevicePath)); }
                    catch(JsonException) { }
                }
                if (selection?.Valid()!=true) selection=null;
                await Run($"shitiWindowsReady({Json(home)},{Json(selection)},{Json(action=="ready")})");
                web.Focus();
                if (smoke) await Smoke();
                return;
            }
            if (!ready) return;
            switch (action)
            {
                case "watchScanners": Watch(); break;
                case "rememberScanner":
                    var selected=msg.GetProperty("item").Deserialize<Scanner>();
                    if (selected?.Valid()==true) Backend.AtomicWrite(DevicePath,JsonSerializer.SerializeToUtf8Bytes(selected));
                    break;
                case "command": await Command(msg.GetProperty("cmd").GetString()!); break;
                case "quit": case "keyEdit": case "keyStatus": case "keyDelete": await Command(action); break;
                case "storageReveal": Process.Start(new ProcessStartInfo(home){UseShellExecute=true}); break;
                case "storageSwitch": case "storageCopy": case "backupSwitch":
                    await Switch(action,action=="backupSwitch"?msg.GetProperty("key").GetString():null);
                    break;
                case "exportPaper": await Export(msg.GetProperty("ids")); break;
                case "print": await Print(msg.GetProperty("pdf").GetBoolean()); break;
            }
        }
        catch
        {
            if (smoke) Fail("自检失败。");
            else if (!allowClose) MessageBox.Show(this,"操作未完成，请检查资料目录、设备或应用组件。","拾题");
        }
    }

    async Task Command(string command)
    {
        if (!ready || closing || backend==null) return;
        try
        {
            if (command is "quit" or "close") await CloseApp(command=="quit");
            else if (command is "keyEdit" or "keyStatus" or "keyDelete")
            {
                var (state,notice)=backend.ManageKey(command);
                await Run($"shitiKeyStatus({Json(state)},{Json(notice)})");
            }
            else if (mock && command.StartsWith("mock-") && Regex.IsMatch(command,@"^mock-[a-z-]{1,24}$"))
            {
                Backend.AtomicWrite(backend.Scenario,Backend.Utf8.GetBytes(command[5..]));
                await Run("refreshScanners(true)");
            }
            else await Run($"desktopCommand({Json(command)})");
        }
        catch { if (!allowClose) MessageBox.Show(this,"无法执行此操作，请稍后重试。","拾题"); }
    }

    async Task CloseApp(bool exit)
    {
        if (closing || allowClose) return;
        if (!ready) { allowClose=true; Close(); return; }
        if (outputBusy) { MessageBox.Show(this,"请先等待输出结束。","拾题"); return; }
        if (!smoke && MessageBox.Show(this,exit?"保存更改并退出拾题？":"保存更改并收起到任务栏？\n可用 Ctrl+Q 退出拾题。",
            "拾题",MessageBoxButton.OKCancel,MessageBoxImage.Question,MessageBoxResult.Cancel)!=MessageBoxResult.OK) return;
        closing=true;
        try
        {
            if (exit)
            {
                string result=await Evaluate("(await desktopClose(true)).state");
                if (result!="closed") throw new InvalidOperationException();
                await backend!.WaitForExit();
                allowClose=true;
                Close();
            }
            else if (await Evaluate("String(await desktopHide())")=="true") WindowState=WindowState.Minimized;
        }
        catch
        {
            if (smoke) Fail("退出失败。");
            else MessageBox.Show(this,"正在处理任务或保存尚未完成，请稍后再试。","拾题");
        }
        finally { closing=false; }
    }
}
