#import <AppKit/AppKit.h>

// pageIDs must describe one complete paper. Only the native host supplies home.
// Completion runs on the main thread with a user-facing result, or nil on cancel.
void ShitiExportPaper(NSWindow *window, NSArray *pageIDs, NSString *home,
                      void (^finished)(NSString *message));
