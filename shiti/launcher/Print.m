#import "Print.h"
#import <PDFKit/PDFKit.h>
#import <UniformTypeIdentifiers/UniformTypeIdentifiers.h>

// The static document is exactly 14 * 70 by 14 * 99 CSS pixels per A4 page.
// Render each page independently to avoid WebKit's print page-break heuristics.
static const CGFloat SheetWidth = 980, SheetHeight = 1386;
static const CGRect A4 = {{0,0},{210*72/25.4,297*72/25.4}};

@interface ShitiPrintJob : NSObject<WKNavigationDelegate>
@property(nonatomic,weak) NSWindow *owner;
@property(nonatomic,weak) WKWebView *source;
@property(nonatomic,strong) WKWebView *renderer;
@property(nonatomic,copy) NSString *title;
@property(nonatomic,strong) NSMutableData *bytes;
@property(nonatomic,assign) CGContextRef context;
@property(nonatomic,assign) NSUInteger count;
@property(nonatomic,assign) NSUInteger index;
@property(nonatomic,assign) BOOL save, saved;
@end

// One panel per application window, retained until the print or save sheet closes.
static ShitiPrintJob *activePrint;

@implementation ShitiPrintJob

- (void)finish:(NSString *)error {
    if (activePrint != self) return;
    self.renderer.navigationDelegate=nil;
    self.renderer=nil;
    if (_context) {
        CGPDFContextClose(_context);
        CGContextRelease(_context);
        _context=NULL;
    }
    [self.source evaluateJavaScript:(self.saved?@"shitiFinishPrint(true)":@"shitiFinishPrint()") completionHandler:nil];
    if (error && self.owner) {
        NSAlert *alert=[NSAlert new];
        alert.messageText=@"无法完成打印或导出";
        alert.informativeText=error;
        [alert beginSheetModalForWindow:self.owner completionHandler:nil];
    }
    activePrint=nil;
}

- (void)writeToURL:(NSURL *)url {
    NSError *error=nil;
    BOOL ok=[self.bytes writeToURL:url options:NSDataWritingAtomic error:&error];
    self.saved=ok;
    [self finish:ok?nil:(error.localizedDescription ?: @"无法保存文件。")];
}

- (void)present {
    CGPDFContextClose(_context);
    CGContextRelease(_context);
    _context=NULL;
    self.renderer.navigationDelegate=nil;
    self.renderer=nil;
    PDFDocument *doc=[[PDFDocument alloc] initWithData:self.bytes];
    if (!self.owner || !doc || doc.pageCount!=self.count) {
        [self finish:@"未生成完整的 A4 练习卷。请重新打开练习卷再试。"];
        return;
    }
#ifdef SHITI_QA
    // Capture the actual pages just before either system panel. QA never spools.
    NSString *destination=self.save?@"SHITI_QA_PDF":@"SHITI_QA_PRINT_PDF";
    NSString *path=NSProcessInfo.processInfo.environment[destination];
    if (path.length) { [self writeToURL:[NSURL fileURLWithPath:path]]; return; }
    if (!self.save) { [self finish:@"验收模式不连接打印机。"]; return; }
#endif
    if (self.save) {
        NSSavePanel *panel=[NSSavePanel savePanel];
        panel.allowedContentTypes=@[UTTypePDF];
        panel.canCreateDirectories=YES;
        panel.nameFieldStringValue=[self.title stringByAppendingPathExtension:@"pdf"];
        [panel beginSheetModalForWindow:self.owner completionHandler:^(NSModalResponse status) {
            if (status==NSModalResponseOK && panel.URL) [self writeToURL:panel.URL];
            else [self finish:nil];
        }];
    } else {
        NSPrintInfo *info=[NSPrintInfo.sharedPrintInfo copy];
        info.paperSize=A4.size;
        info.orientation=NSPaperOrientationPortrait;
        NSPrintOperation *op=[doc printOperationForPrintInfo:info scalingMode:kPDFPrintPageScaleDownToFit autoRotate:NO];
        if (!op) { [self finish:@"无法创建系统打印任务。"];return; }
        op.jobTitle=self.title;
        op.showsPrintPanel=YES;
        op.showsProgressPanel=YES;
        [op runOperationModalForWindow:self.owner delegate:self didRunSelector:@selector(didPrint:success:context:) contextInfo:NULL];
    }
}

- (void)didPrint:(NSPrintOperation *)op success:(BOOL)ok context:(void *)context {
    [self finish:nil];
}

- (void)nextPage {
    if (activePrint!=self) return;
    if (self.index==self.count) { [self present]; return; }
    WKPDFConfiguration *cfg=[WKPDFConfiguration new];
    cfg.rect=CGRectMake(0,SheetHeight*self.index,SheetWidth,SheetHeight);
    [self.renderer createPDFWithConfiguration:cfg completionHandler:^(NSData *data,NSError *error){
        if (activePrint!=self) return;
        CGDataProviderRef provider=data?CGDataProviderCreateWithCFData((__bridge CFDataRef)data):NULL;
        CGPDFDocumentRef src=provider?CGPDFDocumentCreateWithProvider(provider):NULL;
        if (provider) CGDataProviderRelease(provider);
        CGPDFPageRef page=src?CGPDFDocumentGetPage(src,1):NULL;
        if (!page || CGPDFDocumentGetNumberOfPages(src)!=1) {
            if (src) CGPDFDocumentRelease(src);
            [self finish:[NSString stringWithFormat:@"练习卷第 %ld 页生成失败。%@",(long)self.index+1,error.localizedDescription ?: @"请返回预览检查该页题面。"]];
            return;
        }
        CGContextRef ctx=self.context;
        CGPDFContextBeginPage(ctx,NULL);
        CGContextSaveGState(ctx);
        CGContextConcatCTM(ctx,CGPDFPageGetDrawingTransform(page,kCGPDFMediaBox,A4,0,true));
        CGContextDrawPDFPage(ctx,page);
        CGContextRestoreGState(ctx);
        CGPDFContextEndPage(ctx);
        CGPDFDocumentRelease(src);
        self.index++;
        [self nextPage];
    }];
}

- (void)webView:(WKWebView *)view didFinishNavigation:(WKNavigation *)navigation {
    if (activePrint!=self || view!=self.renderer) return;
    self.bytes=[NSMutableData data];
    CGDataConsumerRef consumer=CGDataConsumerCreateWithCFData((__bridge CFMutableDataRef)self.bytes);
    NSDictionary *props=@{(__bridge NSString *)kCGPDFContextTitle:self.title,
                          (__bridge NSString *)kCGPDFContextCreator:@"拾题"};
    self.context=CGPDFContextCreate(consumer,&A4,(__bridge CFDictionaryRef)props);
    CGDataConsumerRelease(consumer);
    if (!_context) { [self finish:@"无法建立练习卷文档。"];return; }
    [self nextPage];
}

- (void)webView:(WKWebView *)view didFailNavigation:(WKNavigation *)nav withError:(NSError *)error {
    [self finish:error.localizedDescription];
}
- (void)webView:(WKWebView *)view didFailProvisionalNavigation:(WKNavigation *)nav withError:(NSError *)error {
    [self finish:error.localizedDescription];
}
- (void)webViewWebContentProcessDidTerminate:(WKWebView *)view {
    [self finish:@"排版进程意外退出，请减少题量再试。"];
}

- (void)start {
    [self.source evaluateJavaScript:@"shitiPrintPayload()" completionHandler:^(id value,NSError *error){
        if (activePrint!=self) return;
        NSDictionary *payload=[value isKindOfClass:NSDictionary.class]?value:nil;
        NSString *html=payload[@"html"];
        NSString *title=payload[@"title"];
        NSNumber *pages=payload[@"count"];
        if (error || ![html isKindOfClass:NSString.class] || !html.length || ![pages isKindOfClass:NSNumber.class] ||
            pages.integerValue<1 || pages.integerValue>1500) {
            [self finish:@"没有可打印内容，或题量过多。"];
            return;
        }
        self.count=pages.integerValue;
        if (![title isKindOfClass:NSString.class] || !title.length) title=@"错题重练";
        self.title=[[title componentsSeparatedByCharactersInSet:[NSCharacterSet characterSetWithCharactersInString:@"/:\n\r"]] componentsJoinedByString:@"-"];
        WKWebViewConfiguration *config=[WKWebViewConfiguration new];
        config.websiteDataStore=WKWebsiteDataStore.nonPersistentDataStore;
        config.defaultWebpagePreferences.allowsContentJavaScript=NO;
        self.renderer=[[WKWebView alloc] initWithFrame:NSMakeRect(0,0,SheetWidth,SheetHeight) configuration:config];
        self.renderer.navigationDelegate=self;
        [self.renderer loadHTMLString:html baseURL:nil];
    }];
}
@end

void ShitiPrint(NSWindow *owner, WKWebView *webView, BOOL savePDF) {
    if (activePrint) return;
    activePrint=[ShitiPrintJob new];
    activePrint.owner=owner;
    activePrint.source=webView;
    activePrint.save=savePDF;
    [activePrint start];
}
