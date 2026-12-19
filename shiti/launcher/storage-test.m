// Offline migration contract. Build with: clang -fobjc-arc -framework Foundation Storage.m storage-test.m -o /tmp/storage-test
#import "Storage.h"
#import <assert.h>
#import <sys/file.h>
#import <sys/stat.h>
#import <fcntl.h>
#import <unistd.h>

static void writeFile(NSString *base,NSString *leaf,NSString *value) {
    assert([value writeToFile:[base stringByAppendingPathComponent:leaf] atomically:YES encoding:NSUTF8StringEncoding error:nil]);
}

static void testRestore(NSString *root,NSString *valid) {
    NSFileManager *fm=NSFileManager.defaultManager;
    NSString *key=@"a0123456789abcdef0123456789abcde";
    NSString *folder=[root stringByAppendingPathComponent:@"Library/Application Support/拾题备份/恢复"];
    NSString *target=[folder stringByAppendingPathComponent:key];
    assert([fm createDirectoryAtPath:folder withIntermediateDirectories:YES attributes:nil error:nil]);
    assert(!ShitiRestoredPath(root,key));
    assert([fm copyItemAtPath:valid toPath:target error:nil]);
    assert([ShitiRestoredPath(root,key) isEqual:target] && !ShitiCheckLibrary(target));
    NSArray *bad=@[NSNull.null,@42,@[],@{},@"",key.uppercaseString,[key substringFromIndex:1],
                   [key stringByAppendingString:@"0"],[key stringByAppendingString:@"\n"],
                   [@"../" stringByAppendingString:[key substringFromIndex:3]],target];
    for(id item in bad)assert(!ShitiRestoredPath(root,item));
    // Even the same directory behind a symlink must be rejected.
    for(NSString *path in @[target,folder,folder.stringByDeletingLastPathComponent]){
        NSString *alternate=[path stringByAppendingString:@"-moved"];
        assert([fm moveItemAtPath:path toPath:alternate error:nil]);
        assert([fm createSymbolicLinkAtPath:path withDestinationPath:alternate error:nil]);
        assert(!ShitiRestoredPath(root,key));
        assert([fm removeItemAtPath:path error:nil]);
        assert([fm moveItemAtPath:alternate toPath:path error:nil]);
        assert([ShitiRestoredPath(root,key) isEqual:target]);
    }
}
int main(void){@autoreleasepool{
    NSFileManager *fm=NSFileManager.defaultManager;
    NSString *root=[NSTemporaryDirectory() stringByAppendingPathComponent:NSUUID.UUID.UUIDString];
    NSString *source=[root stringByAppendingPathComponent:@"原资料"];
    NSString *target=[root stringByAppendingPathComponent:@"data"];
    @try {
        for(NSString *child in @[@"papers/page",@"废纸篓",@"tools"]){
            assert([fm createDirectoryAtPath:[source stringByAppendingPathComponent:child] withIntermediateDirectories:YES
                                  attributes:@{NSFilePosixPermissions:@0700} error:nil]);
        }
        writeFile(source,@"papers/page/sample.png",@"image");
        writeFile(source,@"废纸篓/page",@"removed");
        writeFile(source,@"session.json",@"session");
        writeFile(source,@"service.lock",@"");
        writeFile(source,@"tools/tool",@"tool");
        assert(ShitiCheckDestination(source,[source stringByAppendingPathComponent:@"papers/data"]));
        assert(ShitiCheckDestination(source,[source stringByAppendingPathComponent:@"data"]));
        assert(ShitiCheckLibrary(source));
        NSString *fresh=[root stringByAppendingPathComponent:@"fresh"];
        assert(!ShitiCopyLibrary(source,fresh));
        assert(!ShitiCheckLibrary(fresh));
        writeFile(source,@"archive.json",@"broken");
        assert(ShitiCopyLibrary(source,target));
        assert(![fm fileExistsAtPath:target]);
        writeFile(source,@"archive.json",@"{\"rev\":3,\"data\":{\"name\":\"样例\"}}");
        assert(!ShitiCheckLibrary(source));
        NSString *empty=[root stringByAppendingPathComponent:@"空库"];
        assert([fm createDirectoryAtPath:[empty stringByAppendingPathComponent:@"papers"] withIntermediateDirectories:YES
                              attributes:nil error:nil]);
        writeFile(empty,@"archive.json",@"{\"rev\":0,\"data\":{}}");
        assert(!ShitiCheckLibrary(empty));
        testRestore(root,empty);
        for(NSString *name in @[@"papers/page",@"tools",@"废纸篓"]){
            NSString *inner=[[source stringByAppendingPathComponent:name] stringByAppendingPathComponent:@".hidden"];
            assert([fm createDirectoryAtPath:inner withIntermediateDirectories:NO attributes:nil error:nil]);
            NSString *entry=[inner stringByAppendingPathComponent:@"entry"];
            assert([fm createSymbolicLinkAtPath:entry withDestinationPath:empty error:nil]);
            assert(ShitiCheckLibrary(source) && ShitiCopyLibrary(source,target));
            assert(![fm fileExistsAtPath:target] && [fm removeItemAtPath:entry error:nil]);
            assert(!mkfifo(entry.fileSystemRepresentation,0600));
            assert(ShitiCheckLibrary(source) && ShitiCopyLibrary(source,target));
            assert(![fm fileExistsAtPath:target] && [fm removeItemAtPath:inner error:nil]);
            assert(!ShitiCheckLibrary(empty));
        }
        int lock=open([source stringByAppendingPathComponent:@"service.lock"].fileSystemRepresentation,O_RDWR);
        assert(lock>=0 && !flock(lock,LOCK_EX));
        assert(ShitiCopyLibrary(source,target));
        close(lock);
        assert(!ShitiCopyLibrary(source,target));
        assert(!ShitiCheckLibrary(target));
        assert(ShitiCopyLibrary(source,target));
        for(NSString *name in @[@"papers",@"archive.json",@"废纸篓"]){
            assert([fm contentsEqualAtPath:[source stringByAppendingPathComponent:name] andPath:[target stringByAppendingPathComponent:name]]);
        }
        for(NSString *excluded in @[@"session.json",@"service.lock",@"tools"]){
            assert(![fm fileExistsAtPath:[target stringByAppendingPathComponent:excluded]]);
        }
        writeFile(source,@"archive.json",@"{}");
        assert(!ShitiCheckLibrary(target) && ShitiCheckLibrary(source));
        writeFile(source,@".pending-delete.json",@"{}");
        assert(ShitiCopyLibrary(source,[root stringByAppendingPathComponent:@"another"]));
        puts("PASS isolated library migration and validation");
    } @finally {
        [fm removeItemAtPath:root error:nil];
    }
    return 0;
}}
