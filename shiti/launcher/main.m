// macOS host. The UI and page editor only navigate inside this process's local service.
#import <sys/stat.h>
#import <Cocoa/Cocoa.h>
#import <WebKit/WebKit.h>
#import <UniformTypeIdentifiers/UniformTypeIdentifiers.h>
#import "Print.h"
#import "Keys.h"
#import "PaperPDF.h"
#import "Storage.h"
#import "../ScannerDescriptor.h"

#ifndef SHITI_QA
static NSString *const DataDirectoryKey=@"ShitiDataDirectory";
#endif

@interface ShitiDelegate : NSObject <NSApplicationDelegate, NSWindowDelegate, WKUIDelegate, WKNavigationDelegate, WKScriptMessageHandler, ICDeviceBrowserDelegate>
@property(nonatomic,strong) NSWindow *window;
@property(nonatomic,strong) WKWebView *web;
@property(nonatomic,strong) ICDeviceBrowser *scannerBrowser;
@property(nonatomic,strong) NSTask *backend;
@property(nonatomic,strong) ShitiKeys *keys;
@property(nonatomic,strong) NSURL *entry;
@property(nonatomic,strong) NSProgressIndicator *spinner;
@property(nonatomic,strong) NSTextField *startup;
@property(nonatomic) BOOL closing, owned, ready, failure, appExit, switching;
@property(nonatomic,copy) NSString *dataHome;
@property(nonatomic) BOOL customHome, pendingHome;
#ifdef SHITI_QA
@property(nonatomic) NSInteger testCloseButton;
#endif
@end

static NSMenu *submenu(NSMenu *bar, NSString *name) {
    NSMenuItem *entry=[bar addItemWithTitle:name action:nil keyEquivalent:@""];
    entry.submenu=[[NSMenu alloc] initWithTitle:name];
    return entry.submenu;
}
static NSMenuItem *item(NSMenu *menu,NSString *label, SEL selector,NSString *key) {
    return [menu addItemWithTitle:label action:selector keyEquivalent:key];
}
@implementation ShitiDelegate
- (void)addCommand:(NSString *)cmd label:(NSString *)title shortcut:(NSString *)key to:(NSMenu *)menu {
    NSMenuItem *action=item(menu,title,@selector(command:),key);
    action.target=self;
    action.representedObject=cmd;
}
- (void)menus {
    NSMenu *bar=[NSMenu new];
    NSMenu *app=submenu(bar,@"拾题");
    item(app,@"关于拾题",@selector(orderFrontStandardAboutPanel:),@"");
    [self addCommand:@"settings" label:@"设置…" shortcut:@"," to:app];
    item(app,@"设置 DeepSeek API Key…",@selector(configureKey:),@"").target=self;
    [app addItem:NSMenuItem.separatorItem];
    item(app,@"隐藏拾题",@selector(hide:),@"h");
    item(app,@"隐藏其他应用",@selector(hideOtherApplications:),@"h").keyEquivalentModifierMask=NSEventModifierFlagOption|NSEventModifierFlagCommand;
    item(app,@"显示全部",@selector(unhideAllApplications:),@"");
    [app addItem:NSMenuItem.separatorItem];
    item(app,@"退出拾题",@selector(terminate:),@"q");

    NSMenu *file=submenu(bar,@"文件");
    [self addCommand:@"scan" label:@"新建试卷" shortcut:@"n" to:file];
    [self addCommand:@"open" label:@"导入扫描图片…" shortcut:@"o" to:file];
    [self addCommand:@"addPDF" label:@"添加原卷…" shortcut:@"" to:file];
    [file addItem:NSMenuItem.separatorItem];
    [self addCommand:@"pdf" label:@"导出 PDF…" shortcut:@"s" to:file];
    [self addCommand:@"print" label:@"直接打印…" shortcut:@"p" to:file];
    [file addItem:NSMenuItem.separatorItem];
    item(file,@"关闭窗口",@selector(performClose:),@"w");

    NSMenu *edit=submenu(bar,@"编辑");
    item(edit,@"撤销",@selector(undo:),@"z");
    item(edit,@"重做",@selector(redo:),@"Z");
    [edit addItem:NSMenuItem.separatorItem];
    item(edit,@"剪切",@selector(cut:),@"x");
    item(edit,@"拷贝",@selector(copy:),@"c");
    item(edit,@"粘贴",@selector(paste:),@"v");
    item(edit,@"全选",@selector(selectAll:),@"a");
    [self addCommand:@"find" label:@"搜索" shortcut:@"f" to:edit];

    NSMenu *jump=submenu(bar,@"前往");
    NSArray *names=@[@"首页",@"扫描试卷",@"校对错题",@"试卷管理",@"错题本",@"智能组卷",@"复习计划",@"学情分析"];
    NSArray *cmds=@[@"home",@"scan",@"spark",@"papers",@"book",@"quiz",@"date",@"chart"];
    for (NSUInteger i=0;i<names.count;i++)
        [self addCommand:cmds[i] label:names[i] shortcut:@(i+1).stringValue to:jump];

    NSMenu *window=submenu(bar,@"窗口");
    item(window,@"最小化",@selector(performMiniaturize:),@"m");
    item(window,@"缩放",@selector(performZoom:),@"");
    item(window,@"进入全屏幕",@selector(toggleFullScreen:),@"f").keyEquivalentModifierMask=NSEventModifierFlagCommand|NSEventModifierFlagControl;
    [window addItem:NSMenuItem.separatorItem];
    item(window,@"显示拾题",@selector(show:),@"").target=self;
    NSApp.windowsMenu=window;
    NSMenu *help=submenu(bar,@"帮助");
    [self addCommand:@"help" label:@"拾题使用帮助" shortcut:@"?" to:help];
    [self addCommand:@"about" label:@"本机资料说明" shortcut:@"" to:help];
    NSApp.helpMenu=help;
    NSApp.mainMenu=bar;
}
- (void)show:(id)sender {
    if (self.window.miniaturized) [self.window deminiaturize:nil];
    [self.window makeKeyAndOrderFront:nil];
    [NSApp activate];
}
- (void)configureKey:(id)sender {
    if(!self.ready || self.closing)return;
    [self show:nil];
    [self.keys edit];
}
- (void)command:(NSMenuItem *)sender {
    if(!self.ready || self.closing)return;
    [self show:nil];
    [self.web callAsyncJavaScript:@"await desktopCommand(cmd); return true"
        arguments:@{@"cmd":sender.representedObject} inFrame:nil inContentWorld:WKContentWorld.pageWorld
        completionHandler:nil];
}
- (void)problem:(NSString *)detail {
#ifdef SHITI_QA
    fprintf(stderr,"启动错误 %s\n",detail.UTF8String);exit(2);
#endif
    if (self.closing || self.failure || self.appExit)return;
    self.failure=YES;
    self.ready=NO;
    [self.spinner stopAnimation:nil];
    [self show:nil];
    NSAlert *alert=[NSAlert new];
    alert.messageText=@"拾题暂时无法打开";
    alert.informativeText=detail;
    [alert addButtonWithTitle:@"退出"];
    [alert beginSheetModalForWindow:self.window completionHandler:^(NSModalResponse result){
        self.appExit=YES;
        [NSApp terminate:nil];
    }];
}
- (void)createWindow {
    NSRect bounds=NSScreen.mainScreen.visibleFrame;
    NSRect frame=NSMakeRect(0,0,MIN(1430,bounds.size.width*.93),MIN(935,bounds.size.height*.91-28));
    NSWindowStyleMask style=NSWindowStyleMaskTitled|NSWindowStyleMaskClosable|NSWindowStyleMaskResizable|NSWindowStyleMaskMiniaturizable;
    self.window=[[NSWindow alloc] initWithContentRect:frame styleMask:style backing:NSBackingStoreBuffered defer:NO];
    self.window.title=@"拾题";
    self.window.titlebarSeparatorStyle=NSTitlebarSeparatorStyleLine;
    self.window.collectionBehavior=NSWindowCollectionBehaviorFullScreenPrimary;
    self.window.appearance=[NSAppearance appearanceNamed:NSAppearanceNameAqua];
    self.window.releasedWhenClosed=NO;
    self.window.delegate=self;
    self.window.contentMinSize=NSMakeSize(810,545);
    [self.window center];
    [self.window setFrameAutosaveName:@"拾题主窗口"];
    WKWebViewConfiguration *config=[WKWebViewConfiguration new];
    config.websiteDataStore=WKWebsiteDataStore.nonPersistentDataStore;
    config.preferences.javaScriptCanOpenWindowsAutomatically=NO;
    [config.userContentController addScriptMessageHandler:self name:@"shiti"];
    self.web=[[WKWebView alloc] initWithFrame:self.window.contentView.bounds configuration:config];
    self.web.UIDelegate=self;
    self.web.navigationDelegate=self;
    self.web.allowsBackForwardNavigationGestures=NO;
    self.web.allowsLinkPreview=NO;
    self.web.autoresizingMask=NSViewWidthSizable|NSViewHeightSizable;
    NSView *base=self.window.contentView;
    [base addSubview:self.web];
    self.spinner=[NSProgressIndicator new];
    self.spinner.style=NSProgressIndicatorStyleSpinning;
    self.spinner.controlSize=NSControlSizeRegular;
    self.startup=[NSTextField labelWithString:@"正在打开本机错题本…"];
    self.startup.textColor=NSColor.secondaryLabelColor;
    for(NSView *v in @[self.spinner,self.startup]){
        v.translatesAutoresizingMaskIntoConstraints=NO;
        [base addSubview:v];
        [v.centerXAnchor constraintEqualToAnchor:base.centerXAnchor].active=YES;
    }
    [self.spinner.centerYAnchor constraintEqualToAnchor:base.centerYAnchor constant:-15].active=YES;
    [self.startup.topAnchor constraintEqualToAnchor:self.spinner.bottomAnchor constant:14].active=YES;
    [self.spinner startAnimation:nil];
    [self show:nil];
}
// Keep the device list current after initial discovery. This browser
// only observes arrivals and departures. The capture worker owns all sessions.
- (void)watchScanners {
#ifdef SHITI_QA
    if(!NSProcessInfo.processInfo.environment[@"SHITI_QA_WATCH_SCANNERS"])return;
#endif
    if(self.scannerBrowser)return;
    self.scannerBrowser=[ICDeviceBrowser new];
    self.scannerBrowser.delegate=self;
    self.scannerBrowser.browsedDeviceTypeMask=(ICDeviceTypeMask)(ICDeviceTypeMaskScanner |
        (NSUInteger)ICDeviceLocationTypeMaskLocal | (NSUInteger)ICDeviceLocationTypeMaskBonjour);
    [self.scannerBrowser start];
}
- (void)stopWatchingScanners {
    self.scannerBrowser.delegate=nil;
    [self.scannerBrowser stop];
    self.scannerBrowser=nil;
}
- (void)scannerChanged:(ICDevice *)device present:(BOOL)present {
    if(!self.ready||self.appExit||![device isKindOfClass:ICScannerDevice.class])return;
    NSDictionary *item=ShitiScannerDescriptor(device);
    if(!item)return;
    [self.web callAsyncJavaScript:@"shitiScannerChanged(item,present)" arguments:@{@"item":item,@"present":@(present)}
        inFrame:nil inContentWorld:WKContentWorld.pageWorld completionHandler:nil];
}
- (void)deviceBrowser:(ICDeviceBrowser *)browser didAddDevice:(ICDevice *)device moreComing:(BOOL)more {
    [self scannerChanged:device present:YES];
}
- (void)deviceBrowser:(ICDeviceBrowser *)browser didRemoveDevice:(ICDevice *)device moreGoing:(BOOL)more {
    [self scannerChanged:device present:NO];
}
- (void)startService {
    [self stopWatchingScanners];
    NSBundle *bundle=NSBundle.mainBundle;
    NSString *resource=bundle.resourcePath;
    NSString *folder=[resource stringByAppendingPathComponent:@"Paper"];
    NSString *script=[folder stringByAppendingPathComponent:@"shiti/server.py"];
    NSString *runtime=[resource stringByAppendingPathComponent:@"runtime/bin/python3"];
    NSTask *task=[NSTask new];
    self.backend=task;
    task.executableURL=[NSURL fileURLWithPath:runtime];
    task.currentDirectoryURL=[NSURL fileURLWithPath:folder isDirectory:YES];
    task.arguments=@[@"-s",@"-E",@"-B",script,@"--desktop",@"--key-socket"];
    NSMutableDictionary *env=[@{@"PATH":@"/usr/bin:/bin:/usr/sbin:/sbin",
        @"HOME":NSHomeDirectory(),@"LANG":@"en_US.UTF-8",@"TMPDIR":NSTemporaryDirectory()} mutableCopy];
    for(NSString *key in @[@"USER",@"LOGNAME"]){
        NSString *value=NSProcessInfo.processInfo.environment[key];
        if(value.length)env[key]=value;
    }
#ifdef SHITI_QA
    env[@"SHITI_HOME"]=self.dataHome;
#else
    if([bundle.bundleIdentifier isEqual:@"local.paper.shiti"]){
        env[@"SHITI_DESKTOP_BACKUP"]=@"1";
        env[@"SHITI_ACCOUNT"]=@"1";
    }
    if(self.customHome){
        env[@"SHITI_HOME"]=self.dataHome;
        env[@"SHITI_REQUIRE_HOME"]=@"1";
    }
#endif
    task.environment=env;
    NSPipe *pipe=[NSPipe pipe];
    self.keys=[[ShitiKeys alloc] initWithWindow:self.window web:self.web];
    NSFileHandle *child=[self.keys newChildChannel];
    if(!child){
        [self problem:@"无法建立本机密钥通道，请重新打开拾题。"];
        return;
    }
    task.standardInput=child;
    task.standardOutput=pipe;
    task.standardError=NSFileHandle.fileHandleWithNullDevice;
    NSError *error=nil;
    if(![task launchAndReturnError:&error]){
        [child closeFile];
        [self problem:@"无法启动内置识别服务，请检查应用是否完整。"];
        return;
    }
    [child closeFile];
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^{
        NSData *data=[pipe.fileHandleForReading readDataToEndOfFile];
        id response=data.length?[NSJSONSerialization JSONObjectWithData:data options:0 error:nil]:nil;
        dispatch_async(dispatch_get_main_queue(),^{
            if (self.closing || self.appExit || self.failure)return;
            if(![response isKindOfClass:NSDictionary.class] ||
               ![response[@"port"] isKindOfClass:NSNumber.class] ||
               ![response[@"token"] isKindOfClass:NSString.class] ||
               [response[@"token"] length]!=43){
                [self problem:@"无法连接本机资料库，请确认资料目录可用，然后重新打开拾题。"];
                return;
            }
            self.owned=[response[@"owned"] boolValue];
            NSString *entry=[NSString stringWithFormat:@"http://127.0.0.1:%@/#%@",response[@"port"],response[@"token"]];
            self.entry=[NSURL URLWithString:entry];
            if (self.owned){
                task.terminationHandler=^(NSTask *finished){
                    dispatch_async(dispatch_get_main_queue(),^{
                        if(self.backend==finished && !self.closing && !self.appExit)
                            [self problem:@"本机服务已停止，请重新打开拾题。"];
                    });
                };
            }
            [self.web loadRequest:[NSURLRequest requestWithURL:self.entry cachePolicy:NSURLRequestReloadIgnoringLocalCacheData timeoutInterval:30]];
        });
    });
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW,45*NSEC_PER_SEC),dispatch_get_main_queue(),^{
        if(self.backend==task && !self.entry && !self.ready)[self problem:@"没有收到本机服务的启动响应，请重新打开拾题。"];
    });
}
#ifndef SHITI_QA
- (void)useLibrary:(NSString *)path {
    self.dataHome=path;
    self.customHome=YES;
    self.pendingHome=YES;
}
- (void)locateLibrary:(NSString *)reason {
    // Never manufacture an empty library when a custom volume goes missing.
    NSOpenPanel *panel=[NSOpenPanel openPanel];
    panel.canChooseDirectories=YES;
    panel.canChooseFiles=NO;
    panel.canCreateDirectories=NO;
    panel.prompt=@"打开资料库";
    panel.message=[NSString stringWithFormat:@"%@\n原位置  %@",reason,self.dataHome];
    [panel beginSheetModalForWindow:self.window completionHandler:^(NSModalResponse result){
        if(result!=NSModalResponseOK){[NSApp terminate:nil];return;}
        NSString *path=panel.URL.path;
        NSString *problem=ShitiCheckLibrary(path);
        if(problem){[self locateLibrary:problem];return;}
        [self useLibrary:path];
        [self startService];
    }];
}
- (void)storageProblem:(NSString *)reason {
    NSAlert *alert=[NSAlert new];
    alert.messageText=@"未切换资料库";
    alert.informativeText=reason;
    [alert addButtonWithTitle:@"知道了"];
    [alert beginSheetModalForWindow:self.window completionHandler:nil];
}
- (void)switchLibrary:(NSString *)path copyCurrent:(BOOL)copy {
    self.closing=YES;
    self.switching=YES;
    // Freeze the page after the native confirmation and use the normal save/quit handshake.
    [self.web callAsyncJavaScript:@"return await closeForStorageChange()" arguments:@{}
       inFrame:nil inContentWorld:WKContentWorld.pageWorld completionHandler:^(id result,NSError *error){
        if(![result isEqual:@"closed"]){
            self.closing=NO;
            self.switching=NO;
            [self storageProblem:@"请等待当前任务完成，并确认修改已保存后再重试。"];
            return;
        }
        self.ready=NO;
        NSTask *task=self.backend;
        NSString *source=self.dataHome;
        BOOL strict=self.customHome;
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^{
            [task waitUntilExit];
            NSString *problem=task.terminationStatus?@"本机服务未正常退出，原目录已保留。":nil;
            if(!problem && strict && copy)problem=ShitiCheckLibrary(source);
            if(!problem)problem=copy?ShitiCopyLibrary(source,path):ShitiCheckLibrary(path);
            dispatch_async(dispatch_get_main_queue(),^{
                [self.keys close];
                self.entry=nil;
                self.owned=NO;
                if(!problem)[self useLibrary:path];
                self.closing=NO;
                self.switching=NO;
                if(problem && strict && ShitiCheckLibrary(source)){
                    [self locateLibrary:problem];
                    return;
                }
                if(problem)[self storageProblem:problem];
                [self startService];
            });
        });
    }];
}
- (void)chooseLibrary:(BOOL)copy {
    if(self.window.attachedSheet||self.switching)return;
    if(!self.owned){[self storageProblem:@"请先关闭其他拾题窗口，再重新打开拾题。"];return;}
    NSOpenPanel *panel=[NSOpenPanel openPanel];
    panel.canChooseDirectories=YES;
    panel.canChooseFiles=NO;
    panel.canCreateDirectories=copy;
    panel.prompt=@"选择";
    panel.message=copy?@"选择新位置。拾题会在这里新建 data 文件夹，并复制完整资料。":
        @"选择包含 papers 和 archive.json 的拾题资料目录。请只打开可信来源的资料。";
    [panel beginSheetModalForWindow:self.window completionHandler:^(NSModalResponse result){
        if(result!=NSModalResponseOK)return;
        NSString *path=copy?[panel.URL.path stringByAppendingPathComponent:@"data"]:panel.URL.path;
        NSString *problem=copy?ShitiCheckDestination(self.dataHome,path):ShitiCheckLibrary(path);
        if([path isEqual:self.dataHome])problem=@"当前已使用这个目录。";
        if(problem){[self storageProblem:problem];return;}
        NSAlert *alert=[NSAlert new];
        alert.messageText=copy?@"复制资料并切换到新目录？":@"切换到所选资料库？";
        alert.informativeText=[NSString stringWithFormat:@"目标位置\n%@\n\n拾题会保存并重新载入，保留原目录。两个目录的后续修改不会自动同步。请检查备份设置。",path];
        [alert addButtonWithTitle:@"取消"];
        [alert addButtonWithTitle:copy?@"复制并切换":@"切换资料库"];
        [alert beginSheetModalForWindow:self.window completionHandler:^(NSModalResponse answer){
            if(answer==NSAlertSecondButtonReturn)[self switchLibrary:path copyCurrent:copy];
        }];
    }];
}
- (void)confirmRestoredLibrary:(id)key {
    if(self.window.attachedSheet || self.switching || ![NSBundle.mainBundle.bundleIdentifier isEqual:@"local.paper.shiti"])return;
    if(!self.owned){[self storageProblem:@"请先关闭其他拾题窗口，再重新打开拾题。"];return;}
    NSString *path=ShitiRestoredPath(NSHomeDirectory(),key);
    if(!path){[self storageProblem:@"找不到有效的恢复目录，请重新恢复备份。"];return;}
    if([path isEqual:self.dataHome]){[self storageProblem:@"已在使用这份恢复资料。"];return;}
    NSString *problem=ShitiCheckLibrary(path);
    if(problem){[self storageProblem:problem];return;}
    NSAlert *alert=[NSAlert new];
    alert.messageText=@"切换到恢复的资料库？";
    alert.informativeText=[NSString stringWithFormat:@"备份已恢复到独立资料库。拾题会保存当前更改，保留原目录及其资料。切换后，两份资料不会自动同步。\n\n%@",path];
    [alert addButtonWithTitle:@"取消"];
    [alert addButtonWithTitle:@"切换资料库"];
    [alert beginSheetModalForWindow:self.window completionHandler:^(NSModalResponse response){
        if(response==NSAlertSecondButtonReturn)[self switchLibrary:path copyCurrent:NO];
    }];
}
#endif
- (void)applicationDidFinishLaunching:(NSNotification *)notification {
    [self menus];
    [self createWindow];
#ifdef SHITI_QA
    self.dataHome=NSProcessInfo.processInfo.environment[@"SHITI_HOME"];
    if(!self.dataHome.length){[self problem:@"未指定验收资料目录"];return;}
#else
    self.dataHome=[NSUserDefaults.standardUserDefaults stringForKey:DataDirectoryKey];
    self.customHome=self.dataHome.length>0;
    if(self.customHome){
        NSString *problem=ShitiCheckForLaunch(self.dataHome);
        if(problem){[self locateLibrary:problem];return;}
    }else self.dataHome=[NSHomeDirectory() stringByAppendingPathComponent:@"Library/Application Support/拾题"];
#endif
    [self startService];
}
- (BOOL)applicationShouldHandleReopen:(NSApplication *)sender hasVisibleWindows:(BOOL)flag {
    [self show:nil];return YES;
}
- (BOOL)confirmCloseQuitting:(BOOL)quit {
    NSAlert *alert=[NSAlert new];
    alert.messageText=quit?@"确定要退出拾题吗？":@"确定要关闭窗口吗？";
    alert.informativeText=quit?@"退出前会保存当前更改。":@"拾题会继续运行。点击程序坞中的「拾题」即可重新打开窗口。";
    [alert addButtonWithTitle:@"取消"].keyEquivalent=@"\e";
    [alert addButtonWithTitle:quit?@"退出拾题":@"关闭窗口"];
#ifdef SHITI_QA
    if(self.testCloseButton){
        NSButton *button=alert.buttons[self.testCloseButton-1];
        self.testCloseButton=0;
        NSTimer *timer=[NSTimer timerWithTimeInterval:0.15 repeats:NO block:^(NSTimer *timer){
            [button performClick:nil];
        }];
        [NSRunLoop.mainRunLoop addTimer:timer forMode:NSModalPanelRunLoopMode];
    }
#endif
    return [alert runModal]==NSAlertSecondButtonReturn;
}
- (BOOL)windowShouldClose:(NSWindow *)window {
    if(window.attachedSheet||self.closing||self.switching||NSApp.modalWindow)return NO;
    if(![self confirmCloseQuitting:NO])return NO;
    if(!self.ready){[window orderOut:nil];return NO;}
    self.closing=YES;
    [self.web callAsyncJavaScript:@"return await desktopHide()" arguments:@{}
        inFrame:nil inContentWorld:WKContentWorld.pageWorld completionHandler:^(id ok,NSError *error){
        self.closing=NO;
        if([ok isEqual:@YES] && !error){[window orderOut:nil];return;}
        [self show:nil];
        if(error){
            NSAlert *alert=[NSAlert new];
            alert.messageText=@"无法确认更改是否已保存";
            alert.informativeText=@"已保留当前窗口，请检查资料库后再关闭。";
            [alert beginSheetModalForWindow:window completionHandler:nil];
        }
    }];
    return NO;
}
- (void)reply:(BOOL)ok {
    self.appExit=ok;
    self.closing=NO;
    [NSApp replyToApplicationShouldTerminate:ok];
}
- (NSApplicationTerminateReply)applicationShouldTerminate:(NSApplication *)sender {
    if(self.switching)return NSTerminateCancel;
    if(self.appExit||self.failure||!self.ready)return NSTerminateNow;
    if(self.closing||self.window.attachedSheet||NSApp.modalWindow)return NSTerminateCancel;
    if(![self confirmCloseQuitting:YES])return NSTerminateCancel;
    self.closing=YES;
    [self.web callAsyncJavaScript:@"return await desktopClose(owned)" arguments:@{@"owned":@(self.owned)}
        inFrame:nil inContentWorld:WKContentWorld.pageWorld completionHandler:^(id result, NSError *error){
        NSString *state=[result isKindOfClass:NSDictionary.class]?result[@"state"]:nil;
        if([state isEqual:@"closed"]){[self reply:YES];return;}
        [self show:nil];
        NSAlert *alert=[NSAlert new];
        BOOL busy=[state isEqual:@"busy"]||[state isEqual:@"server"];
        alert.messageText=busy?@"请等待当前任务结束":@"有更改尚未保存";
        alert.informativeText=busy?@"当前正在处理试卷或准备打印。完成后请再退出拾题。":@"无法确认最后的改动是否已保存。你可以返回检查，或放弃未保存的更改并退出。";
        [alert addButtonWithTitle:@"返回拾题"];
        if(!busy)[alert addButtonWithTitle:@"放弃更改并退出"];
        [alert beginSheetModalForWindow:self.window completionHandler:^(NSModalResponse answer){
            [self reply:answer==NSAlertSecondButtonReturn];
        }];
    }];
    return NSTerminateLater;
}
- (void)applicationWillTerminate:(NSNotification *)notification {
    self.appExit=YES;
    [self stopWatchingScanners];
    [self.keys close];
    [self.web.configuration.userContentController removeScriptMessageHandlerForName:@"shiti"];
}
- (BOOL)allowed:(NSURL *)url {
    return [url.scheme isEqual:@"http"] && [url.host isEqual:@"127.0.0.1"] &&
           [url.port isEqual:self.entry.port] && [url.path isEqual:@"/"] && !url.user && !url.password;
}
- (void)webView:(WKWebView *)web decidePolicyForNavigationAction:(WKNavigationAction *)action decisionHandler:(void (^)(WKNavigationActionPolicy))decide {
    NSURL *url=action.request.URL;
    BOOL frame=action.targetFrame && !action.targetFrame.mainFrame &&
       ([url.absoluteString isEqual:@"about:srcdoc"]||[url.absoluteString isEqual:@"about:blank"]);
    BOOL page=action.targetFrame.mainFrame && [self allowed:url] && action.navigationType==WKNavigationTypeOther;
    decide((frame||page)?WKNavigationActionPolicyAllow:WKNavigationActionPolicyCancel);
}
- (void)webView:(WKWebView *)web didFinishNavigation:(WKNavigation *)navigation {
    [self.spinner stopAnimation:nil];
    [self.spinner removeFromSuperview];
    [self.startup removeFromSuperview];
}
- (void)webView:(WKWebView *)web didFailProvisionalNavigation:(WKNavigation *)navigation withError:(NSError *)error {
    if(error.code!=NSURLErrorCancelled)[self problem:@"打开本机窗口失败，请重新启动拾题。"];
}
- (void)webView:(WKWebView *)web didFailNavigation:(WKNavigation *)navigation withError:(NSError *)error {
    if(error.code!=NSURLErrorCancelled)[self problem:@"本机页面加载失败，请退出后再试。"];
}
- (void)webViewWebContentProcessDidTerminate:(WKWebView *)web {
    if(self.closing||self.appExit||self.switching)return;
    self.ready=NO;
    [web loadRequest:[NSURLRequest requestWithURL:self.entry]];
}
- (void)userContentController:(WKUserContentController *)controller didReceiveScriptMessage:(WKScriptMessage *)msg {
    if(msg.webView!=self.web|| !msg.frameInfo.mainFrame || ![self allowed:self.web.URL] ||
       ![msg.body isKindOfClass:NSDictionary.class])return;
    NSDictionary *payload=msg.body;
    NSString *name=payload[@"action"];
    if(![name isKindOfClass:NSString.class])return;
#ifdef SHITI_QA
    if([name isEqual:@"snapshot"]){[self testSnapshot:payload[@"name"]];return;}
    if([name isEqual:@"panel"]){
        NSWindow *sheet=self.window.attachedSheet;
        if(sheet){
            fprintf(stderr,"PASS native panel %s\n",NSStringFromClass(sheet.class).UTF8String);
            [sheet cancelOperation:nil];
        }else fprintf(stderr,"No panel found\n");
        return;
    }
#endif
    if(([name isEqual:@"ready"] || [name isEqual:@"recoveryReady"]) && !self.closing){
        self.ready=YES;
        [self.web.window makeFirstResponder:self.web];
        // Home has rendered. Discovery and the driver session must never gate ready.
        BOOL autoCheck=[name isEqual:@"ready"];
#ifdef SHITI_QA
        // Hardware is opt-in. Offline tests invoke the same startup hook with mocks.
        autoCheck=NSProcessInfo.processInfo.environment[@"SHITI_QA_WATCH_SCANNERS"]!=nil;
        [self runTest];
#else
        // Only commit a selected path once boot() has actually read its library.
        // A failed launch must reopen the previous location next time.
        if(self.pendingHome){
            [NSUserDefaults.standardUserDefaults setObject:self.dataHome forKey:DataDirectoryKey];
            self.pendingHome=NO;
        }
#endif
        [self.web callAsyncJavaScript:@"shitiStorageReady(path);if(autoCheck)startScannerMonitoring();return true"
            arguments:@{@"path":self.dataHome,@"autoCheck":@(autoCheck)}
            inFrame:nil inContentWorld:WKContentWorld.pageWorld completionHandler:nil];
    }else if([name isEqual:@"watchScanners"] && self.ready && !self.closing){
        [self watchScanners];
    }else if([name isEqual:@"storageReveal"] && self.ready && !self.closing){
        [NSWorkspace.sharedWorkspace openURL:[NSURL fileURLWithPath:self.dataHome isDirectory:YES]];
#ifndef SHITI_QA
    }else if(([name isEqual:@"storageCopy"] || [name isEqual:@"storageSwitch"]) && self.ready && !self.closing){
        [self chooseLibrary:[name isEqual:@"storageCopy"]];
    }else if([name isEqual:@"backupSwitch"] && self.ready && !self.closing){
        [self confirmRestoredLibrary:payload[@"key"]];
#endif
    }else if([name isEqual:@"exportPaper"] && self.ready && !self.closing){
        ShitiExportPaper(self.window,payload[@"ids"],self.dataHome,^(NSString *message){
            [self.web callAsyncJavaScript:@"paperExportFinished(message);return true"
                 arguments:@{@"message":message?:@""} inFrame:nil inContentWorld:WKContentWorld.pageWorld completionHandler:nil];
        });
    }else if([name isEqual:@"keyStatus"]){
        [self.keys status];
    }else if([name isEqual:@"keyEdit"] && self.ready && !self.closing){
        [self.keys edit];
    }else if([name isEqual:@"keyDelete"] && self.ready && !self.closing){
        [self.keys confirmDeletion];
    }else if([name isEqual:@"quit"]){
        [NSApp terminate:nil];
    }else if([name isEqual:@"print"]&&self.ready&&!self.closing){
        ShitiPrint(self.window,self.web,[payload[@"pdf"] isEqual:@YES]);
    }
}
- (void)webView:(WKWebView *)web runOpenPanelWithParameters:(WKOpenPanelParameters *)params initiatedByFrame:(WKFrameInfo *)frame completionHandler:(void (^)(NSArray<NSURL *> *))done {
    if(!frame.mainFrame){done(nil);return;}
    NSOpenPanel *panel=[NSOpenPanel openPanel];
    panel.canChooseDirectories=NO;
    panel.canChooseFiles=YES;
    // Only the original-paper picker accepts multiple files. The scan importer
    // still takes exactly one image. Use WebKit's current request, not the last click.
    BOOL originals=params.allowsMultipleSelection;
    panel.allowsMultipleSelection=originals;
    NSArray<UTType *> *images=@[UTTypePNG,UTTypeJPEG,UTTypeTIFF,UTTypeWebP];
    panel.allowedContentTypes=originals?[images arrayByAddingObjectsFromArray:@[UTTypePDF,UTTypeHEIC,UTTypeHEIF]]:images;
    panel.message=originals?@"选择原版试卷，可选一份 PDF 或多张图片":@"选择一张扫描图片";
    [panel beginSheetModalForWindow:self.window completionHandler:^(NSModalResponse status){
        done(status==NSModalResponseOK?panel.URLs:nil);
    }];
}
- (void)webView:(WKWebView *)web runJavaScriptAlertPanelWithMessage:(NSString *)message initiatedByFrame:(WKFrameInfo *)frame completionHandler:(void (^)(void))done {
    NSAlert *alert=[NSAlert new];alert.messageText=message;
    [alert beginSheetModalForWindow:self.window completionHandler:^(NSModalResponse result){done();}];
}
- (void)webView:(WKWebView *)web runJavaScriptConfirmPanelWithMessage:(NSString *)message initiatedByFrame:(WKFrameInfo *)frame completionHandler:(void (^)(BOOL))done {
    NSAlert *alert=[NSAlert new];
    alert.messageText=message;
    [alert addButtonWithTitle:@"确认"];
    [alert addButtonWithTitle:@"取消"];
    [alert beginSheetModalForWindow:self.window completionHandler:^(NSModalResponse result){done(result==NSAlertFirstButtonReturn);}];
}
#ifdef SHITI_QA
#include "smoke.inc"
#endif
@end
int main(void) {
    @autoreleasepool {
        umask(0077);
        NSApplication *app=[NSApplication sharedApplication];
        [app setActivationPolicy:NSApplicationActivationPolicyRegular];
        __attribute__((objc_precise_lifetime)) ShitiDelegate *delegate=[ShitiDelegate new];
        app.delegate=delegate;
        [app run];
    }
    return 0;
}
