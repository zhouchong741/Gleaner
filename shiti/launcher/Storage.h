#import <Foundation/Foundation.h>

// nil indicates success. Only the native directory picker supplies the paths.
NSString *ShitiCheckLibrary(NSString *home);
NSString *ShitiCheckDestination(NSString *source, NSString *destination);
NSString *ShitiCopyLibrary(NSString *source, NSString *destination);
