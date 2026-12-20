#import "Storage.h"
#import <sys/file.h>
#import <sys/stat.h>
#import <fcntl.h>
#import <unistd.h>
#import <stdio.h>

static BOOL directory(NSString *path) {
    struct stat st;
    return path.isAbsolutePath && !lstat(path.fileSystemRepresentation,&st) && S_ISDIR(st.st_mode);
}

static BOOL regularFile(NSString *path) {
    struct stat st;
    return !lstat(path.fileSystemRepresentation,&st) && S_ISREG(st.st_mode);
}

static NSString *const restoreRoot=@"Library/Application Support/拾题备份/恢复";

NSString *ShitiRestoredPath(NSString *userHome, id key) {
    if(![key isKindOfClass:NSString.class] || [key length]!=32)return nil;
    NSCharacterSet *invalid=[NSCharacterSet characterSetWithCharactersInString:@"0123456789abcdef"].invertedSet;
    if([key rangeOfCharacterFromSet:invalid].location!=NSNotFound || !directory(userHome))return nil;
    NSString *path=userHome;
    // lstat each component, including the key. Reject redirected parent folders.
    for(NSString *component in [restoreRoot.pathComponents arrayByAddingObject:key]){
        path=[path stringByAppendingPathComponent:component];
        if(!directory(path))return nil;
    }
    return path;
}

// Check the entire tree, including hidden entries, before opening or copying.
// A nested link could route future writes to a different library.
static BOOL safeTree(NSString *path, BOOL optional) {
    struct stat st;
    if(lstat(path.fileSystemRepresentation,&st))return optional && errno==ENOENT;
    if(!S_ISDIR(st.st_mode))return NO;
    __block BOOL failed=NO;
    NSDirectoryEnumerator *iterator=[NSFileManager.defaultManager
        enumeratorAtURL:[NSURL fileURLWithPath:path isDirectory:YES]
        includingPropertiesForKeys:@[] options:0
        errorHandler:^BOOL(__unused NSURL *url,__unused NSError *error){failed=YES;return NO;}];
    for(NSURL *entry in iterator){
        if(lstat(entry.fileSystemRepresentation,&st) || (!S_ISDIR(st.st_mode) && !S_ISREG(st.st_mode)))return NO;
    }
    return iterator && !failed;
}

static NSString *checkTrees(NSString *home) {
    for(NSString *name in @[@"papers",@"tools",@"废纸篓",@".archive-history",@"未同步编辑"]){
        if(!safeTree([home stringByAppendingPathComponent:name],![name isEqual:@"papers"]))
            return @"资料目录包含符号链接、特殊文件或无法读取的项目，请检查后重试。";
    }
    return nil;
}

static NSString *checkLibrary(NSString *home, BOOL launch) {
    // Recheck after waiting for the old service and on subsequent launches.
    if([home.stringByDeletingLastPathComponent isEqual:[NSHomeDirectory() stringByAppendingPathComponent:restoreRoot]] &&
       ![ShitiRestoredPath(NSHomeDirectory(),home.lastPathComponent) isEqual:home])
        return @"恢复目录已更改或不可用，请重新恢复备份。";
    if(!directory(home) || !directory([home stringByAppendingPathComponent:@"papers"]))
        return @"找不到资料目录或其中的 papers 文件夹。请连接原磁盘或重新选择资料库。";
    NSString *archive=[home stringByAppendingPathComponent:@"archive.json"];
    struct stat st;
    if(lstat(archive.fileSystemRepresentation,&st)?errno!=ENOENT:!S_ISREG(st.st_mode))
        return @"资料索引路径异常，请检查资料库。";
    NSData *bytes=regularFile(archive)?[NSData dataWithContentsOfFile:archive]:nil;
    id state=bytes?[NSJSONSerialization JSONObjectWithData:bytes options:0 error:nil]:nil;
    if(![state isKindOfClass:NSDictionary.class] || ![state[@"rev"] isKindOfClass:NSNumber.class] ||
       ![state[@"data"] isKindOfClass:NSDictionary.class]){
        if(!launch || !directory([home stringByAppendingPathComponent:@".archive-history"]))
            return @"缺少有效的 archive.json。请选择完整的拾题资料目录。";
    }
    NSFileManager *fm=NSFileManager.defaultManager;
    NSString *problem=checkTrees(home);
    if(problem)return problem;
    for(NSString *name in @[@"session.json",@"service.lock",@".pending-delete.json"]){
        struct stat st;
        NSString *path=[home stringByAppendingPathComponent:name];
        if(lstat(path.fileSystemRepresentation,&st)?errno!=ENOENT:!S_ISREG(st.st_mode))
            return @"本机服务文件异常，请检查资料库。";
    }
    NSString *papers=[home stringByAppendingPathComponent:@"papers"];
    if(![fm isWritableFileAtPath:home] || ![fm isWritableFileAtPath:papers])
        return @"资料目录不可写。请检查磁盘和文件夹权限。";
    return nil;
}

NSString *ShitiCheckLibrary(NSString *home) { return checkLibrary(home,NO); }
NSString *ShitiCheckForLaunch(NSString *home) { return checkLibrary(home,YES); }

NSString *ShitiCheckDestination(NSString *source, NSString *destination) {
    NSString *parent=destination.stringByDeletingLastPathComponent;
    if(!directory(source) || !directory(parent))return @"资料目录或目标文件夹不可用。";
    NSURL *from=[NSURL fileURLWithPath:source isDirectory:YES].URLByResolvingSymlinksInPath;
    NSURL *to=[NSURL fileURLWithPath:parent isDirectory:YES].URLByResolvingSymlinksInPath;
    NSURLRelationship rel;
    if(![NSFileManager.defaultManager getRelationship:&rel ofDirectoryAtURL:from toItemAtURL:to error:nil] ||
       rel!=NSURLRelationshipOther)
        return @"请选择当前资料目录以外的位置。";
    struct stat st;
    if(!lstat(destination.fileSystemRepresentation,&st) || errno!=ENOENT)
        return @"所选文件夹下已有 data，无法覆盖。请改选其他位置，或用「切换资料库」打开已有资料。";
    return nil;
}

static NSString *copyToStage(NSString *source, NSString *stage) {
    NSFileManager *fm=NSFileManager.defaultManager;
    NSString *problem=checkTrees(source);
    if(problem)return problem;
    NSString *failure=@"资料复制失败，请检查磁盘可用空间及权限。原目录已保留。";
    if([fm fileExistsAtPath:[source stringByAppendingPathComponent:@".pending-delete.json"]] ||
       [fm fileExistsAtPath:[source stringByAppendingPathComponent:@".pending-pages"]])
        return @"仍有待恢复的资料操作。请重新打开原资料库后再迁移。";
    // Only persistent data travels. Never copy a live session, lock or executable cache.
    for(NSString *item in @[@"papers",@"archive.json",@"废纸篓",@".archive-history",@"未同步编辑"]){
        NSString *src=[source stringByAppendingPathComponent:item];
        NSString *dst=[stage stringByAppendingPathComponent:item];
        struct stat st;
        if(lstat(src.fileSystemRepresentation,&st)){
            if(errno!=ENOENT || [item isEqual:@"papers"])return failure;
            if([item isEqual:@"archive.json"]){
                // A newly-created default library has no archive until the first save.
                if(![@"{\"rev\":0,\"data\":{}}" writeToFile:dst atomically:YES encoding:NSUTF8StringEncoding error:nil])
                    return failure;
            }
            continue;
        }
        if([item isEqual:@"archive.json"]?!S_ISREG(st.st_mode):!S_ISDIR(st.st_mode))return failure;
        if(![fm copyItemAtPath:src toPath:dst error:nil] || ![fm contentsEqualAtPath:src andPath:dst])return failure;
    }
    return ShitiCheckLibrary(stage);
}

NSString *ShitiCopyLibrary(NSString *source, NSString *destination) {
    NSString *problem=ShitiCheckDestination(source,destination);
    if(problem)return problem;
    NSString *lock=[source stringByAppendingPathComponent:@"service.lock"];
    int fd=open(lock.fileSystemRepresentation,O_RDWR|O_NOFOLLOW|O_CLOEXEC);
    if(fd<0 || flock(fd,LOCK_EX|LOCK_NB)){
        if(fd>=0)close(fd);
        return @"资料库已被其他窗口使用或无法锁定，请关闭其他窗口后重试。";
    }
    NSFileManager *fm=NSFileManager.defaultManager;
    NSString *stage=[destination.stringByDeletingLastPathComponent stringByAppendingPathComponent:
        [@".shiti-migrate-" stringByAppendingString:NSUUID.UUID.UUIDString]];
    if(![fm createDirectoryAtPath:stage withIntermediateDirectories:NO attributes:@{NSFilePosixPermissions:@0700} error:nil]){
        close(fd);
        return @"无法创建资料目录。请检查文件夹的读写权限。";
    }
    problem=copyToStage(source,stage);
    // A concurrent writer could create a destination after the picker check.
    if(!problem && renamex_np(stage.fileSystemRepresentation,destination.fileSystemRepresentation,RENAME_EXCL))
        problem=@"目标目录已存在或磁盘不支持安全迁移。请另选位置。";
    if(problem)[fm removeItemAtPath:stage error:nil];
    close(fd);
    return problem;
}
