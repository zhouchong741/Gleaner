#import <Foundation/Foundation.h>

// The caller supplies the system user's home, never a WebView-specified path.
// Returns nil unless key identifies a real directory under the fixed restore root.
NSString *ShitiRestoredPath(NSString *userHome, id key);

// nil indicates success.
NSString *ShitiCheckLibrary(NSString *home);
NSString *ShitiCheckForLaunch(NSString *home);
NSString *ShitiCheckDestination(NSString *source, NSString *destination);
NSString *ShitiCopyLibrary(NSString *source, NSString *destination);
