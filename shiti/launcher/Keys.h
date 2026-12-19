#import <Cocoa/Cocoa.h>
#import <WebKit/WebKit.h>

// The web UI can ask for status and present native sheets. Only the bundled
// recognition process gets a secret, on demand, over the inherited socket.
@interface ShitiKeys : NSObject
- (instancetype)initWithWindow:(NSWindow *)window web:(WKWebView *)web;
- (NSFileHandle *)newChildChannel;
- (void)status;
- (void)edit;
- (void)confirmDeletion;
- (void)close;
@end
