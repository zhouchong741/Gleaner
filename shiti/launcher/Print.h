#import <Cocoa/Cocoa.h>
#import <WebKit/WebKit.h>

/// Render a prepared, self-contained exercise document. Must run on the main thread.
void ShitiPrint(NSWindow *owner, WKWebView *webView, BOOL savePDF);
