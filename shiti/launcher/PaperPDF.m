#import "PaperPDF.h"
#import <CoreGraphics/CoreGraphics.h>
#import <ImageIO/ImageIO.h>
#import <UniformTypeIdentifiers/UniformTypeIdentifiers.h>
#import <fcntl.h>
#import <sys/stat.h>
#import <unistd.h>

static const CGRect PaperA4={{0,0},{210*72/25.4,297*72/25.4}};

static BOOL PageID(id value) {
    if (![value isKindOfClass:NSString.class] || [value length]!=20) return NO;
    NSCharacterSet *hex=[NSCharacterSet characterSetWithCharactersInString:@"0123456789abcdef"];
    return [value rangeOfCharacterFromSet:hex.invertedSet].location==NSNotFound;
}

// All reads below the trusted library root use fixed filenames and validated IDs.
// Reject symlinks in either the page directory or the file itself.
static NSData *ReadPageFile(int papers, NSString *page, NSString *name, off_t limit) {
    NSString *file=[page stringByAppendingPathComponent:name];
    int fd=openat(papers,file.fileSystemRepresentation,O_RDONLY|O_NOFOLLOW_ANY|O_NONBLOCK|O_CLOEXEC);
    if(fd<0)return nil;
    struct stat st;
    if(fstat(fd,&st) || !S_ISREG(st.st_mode) || st.st_size<=0 || st.st_size>limit){
        close(fd);
        return nil;
    }
    NSFileHandle *handle=[[NSFileHandle alloc] initWithFileDescriptor:fd closeOnDealloc:YES];
    NSData *contents=[handle readDataToEndOfFileAndReturnError:nil];
    [handle closeAndReturnError:nil];
    return contents.length==(NSUInteger)st.st_size?contents:nil;
}

// The native PDF writer reads originals directly, bypassing the web catalog.
static BOOL ActiveExam(NSString *home, NSString *group) {
    NSString *path=[home stringByAppendingPathComponent:@"archive.json"];
    struct stat st;
    if(lstat(path.fileSystemRepresentation,&st))return errno==ENOENT;
    if(!S_ISREG(st.st_mode))return NO;
    NSData *raw=[NSData dataWithContentsOfFile:path];
    id archive=raw?[NSJSONSerialization JSONObjectWithData:raw options:0 error:nil]:nil;
    if(![archive isKindOfClass:NSDictionary.class])return NO;
    id deleted=archive[@"deleted"];
    return !deleted || ([deleted isKindOfClass:NSDictionary.class] && !deleted[group]);
}

static NSArray *PagesInOrder(NSString *home, NSArray *ids) {
    if(![ids isKindOfClass:NSArray.class] || !ids.count)return nil;
    for(id page in ids)if(!PageID(page))return nil;
    NSSet *requested=[NSSet setWithArray:ids];
    if(requested.count!=ids.count)return nil;
    NSString *dir=[home stringByAppendingPathComponent:@"papers"];
    int papers=open(dir.fileSystemRepresentation,O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
    if(papers<0)return nil;
    NSMutableArray *pages=[NSMutableArray array];
    NSArray *names=[NSFileManager.defaultManager contentsOfDirectoryAtPath:dir error:nil];
    NSMutableSet *others=[NSMutableSet set];
    for(NSString *name in names) @autoreleasepool {
        if(!PageID(name))continue;
        NSData *raw=ReadPageFile(papers,name,@"page.json",1024*1024);
        id record=raw?[NSJSONSerialization JSONObjectWithData:raw options:0 error:nil]:nil;
        if(![record isKindOfClass:NSDictionary.class] || !PageID(record[@"group"]))continue;
        if(![requested containsObject:name]){
            if(![record[@"stage"] isEqual:@"new"])[others addObject:record[@"group"]];
            continue;
        }
        if(![record[@"id"] isEqual:name] ||
           ![@[@"local",@"prepared",@"ready"] containsObject:record[@"stage"]] ||
           ![record[@"part"] isKindOfClass:NSNumber.class] ||
           ![@[@0,@90,@180,@270] containsObject:record[@"angle"]])continue;
        [pages addObject:record];
    }
    close(papers);
    if(pages.count!=ids.count)return nil;
    [pages sortUsingComparator:^NSComparisonResult(NSDictionary *a, NSDictionary *b) {
        return [a[@"part"] compare:b[@"part"]];
    }];
    NSString *group=pages.firstObject[@"group"];
    if(![requested containsObject:group] || [others containsObject:group] || !ActiveExam(home,group))return nil;
    for(NSUInteger i=0;i<pages.count;i++){
        if(![pages[i][@"group"] isEqual:group] || ![pages[i][@"part"] isEqual:@(i+1)])return nil;
    }
    return pages;
}

static BOOL DrawOriginal(CGContextRef pdf,int papers,NSDictionary *page) {
    NSData *raw=ReadPageFile(papers,page[@"id"],@"original.png",160LL*1024*1024);
    if(!raw)return NO;
    CGImageSourceRef source=CGImageSourceCreateWithData((__bridge CFDataRef)raw,NULL);
    if(!source)return NO;
    CGImageRef image=NULL;
    if(CGImageSourceGetCount(source)==1 && CGImageSourceGetStatus(source)==kCGImageStatusComplete &&
       [(__bridge NSString *)CGImageSourceGetType(source) isEqual:UTTypePNG.identifier]){
        NSDictionary *props=CFBridgingRelease(CGImageSourceCopyPropertiesAtIndex(source,0,NULL));
        NSUInteger w=[props[(__bridge id)kCGImagePropertyPixelWidth] unsignedIntegerValue];
        NSUInteger h=[props[(__bridge id)kCGImagePropertyPixelHeight] unsignedIntegerValue];
        if(w && h && w<=12000 && h<=12000 && w*h<=45000000) {
            NSDictionary *opts=@{(__bridge id)kCGImageSourceShouldCacheImmediately:@YES};
            image=CGImageSourceCreateImageAtIndex(source,0,(__bridge CFDictionaryRef)opts);
            if(image && CGImageSourceGetStatusAtIndex(source,0)!=kCGImageStatusComplete){
                CGImageRelease(image);
                image=NULL;
            }
        }
    }
    CFRelease(source);
    if(!image)return NO;
    CGFloat w=CGImageGetWidth(image), h=CGImageGetHeight(image);
    NSInteger angle=[page[@"angle"] integerValue];
    BOOL swap=angle==90 || angle==270;
    CGFloat scale=MIN(PaperA4.size.width/(swap?h:w),PaperA4.size.height/(swap?w:h));
    CGPDFContextBeginPage(pdf,NULL);
    CGContextSaveGState(pdf);
    CGContextSetRGBFillColor(pdf,1,1,1,1);
    CGContextFillRect(pdf,PaperA4);
    CGContextTranslateCTM(pdf,CGRectGetMidX(PaperA4),CGRectGetMidY(PaperA4));
    CGContextRotateCTM(pdf,-angle*M_PI/180);
    CGContextScaleCTM(pdf,scale,scale);
    CGContextDrawImage(pdf,CGRectMake(-w/2,-h/2,w,h),image);
    CGContextRestoreGState(pdf);
    CGPDFContextEndPage(pdf);
    CGImageRelease(image);
    return YES;
}

typedef struct {int fd; BOOL failed;} PaperFile;

static size_t WriteBytes(void *state,const void *bytes,size_t length) {
    PaperFile *file=state;
    size_t pos=0;
    while(pos<length && !file->failed){
        ssize_t n=write(file->fd,(const char *)bytes+pos,length-pos);
        if(n<0 && errno==EINTR)continue;
        if(n<=0)file->failed=YES;
        else pos+=n;
    }
    return pos;
}

// Stream directly to a private sibling file. A failed page or write must never
// leave a partial PDF in place of a previously saved document.
static NSString *WritePaper(NSArray *pages,NSString *home,NSURL *url) {
    NSString *failure=@"无法保存整卷 PDF，请检查可用空间或更换保存位置。";
    NSURL *parent=url.URLByDeletingLastPathComponent.URLByResolvingSymlinksInPath;
    if(!url.isFileURL || [parent.path isEqual:home] ||
       [parent.path hasPrefix:[home stringByAppendingString:@"/"]])
        return @"请将 PDF 保存至拾题资料目录以外的位置。";
    NSString *dir=[home stringByAppendingPathComponent:@"papers"];
    int papers=open(dir.fileSystemRepresentation,O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
    if(papers<0)return @"未找到试卷资料，请重新打开试卷。";
    NSURL *tmp=[parent URLByAppendingPathComponent:[@".shiti-" stringByAppendingString:NSUUID.UUID.UUIDString]];
    PaperFile file={open(tmp.fileSystemRepresentation,O_CREAT|O_EXCL|O_WRONLY|O_CLOEXEC,0600),NO};
    if(file.fd<0){close(papers);return failure;}
    CGDataConsumerCallbacks callbacks={WriteBytes,NULL};
    CGDataConsumerRef sink=CGDataConsumerCreate(&file,&callbacks);
    CGContextRef pdf=sink?CGPDFContextCreate(sink,&PaperA4,NULL):NULL;
    if(sink)CGDataConsumerRelease(sink);
    NSString *error=pdf?nil:failure;
    if(pdf){
        for(NSDictionary *page in pages) @autoreleasepool {
            if(!DrawOriginal(pdf,papers,page)){
                error=[NSString stringWithFormat:@"第 %@ 页原图缺失或损坏，未导出整卷。请检查该页扫描件。",page[@"part"]];
                break;
            }
            if(file.failed)break;
        }
        CGPDFContextClose(pdf);
        CGContextRelease(pdf);
    }
    close(papers);
    if(fsync(file.fd))error=failure;
    if(close(file.fd) || file.failed)error=failure;
    if(!error){
        CGPDFDocumentRef doc=CGPDFDocumentCreateWithURL((__bridge CFURLRef)tmp);
        if(!doc || CGPDFDocumentGetNumberOfPages(doc)!=pages.count)error=failure;
        if(doc)CGPDFDocumentRelease(doc);
    }
    if(!error && !ActiveExam(home,pages.firstObject[@"group"]))error=@"试卷已删除或资料已变化，未导出整卷。";
    if(!error && rename(tmp.fileSystemRepresentation,url.fileSystemRepresentation))error=failure;
    if(error)unlink(tmp.fileSystemRepresentation);
    return error;
}

void ShitiExportPaper(NSWindow *window, NSArray *pageIDs, NSString *home,
                      void (^finished)(NSString *message)) {
    if(!home.isAbsolutePath || ![pageIDs isKindOfClass:NSArray.class] || !pageIDs.count){
        finished(@"请选择一份已保存的试卷。");
        return;
    }
    dispatch_queue_t worker=dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0);
    dispatch_async(worker,^{
        NSArray *pages=PagesInOrder(home,pageIDs);
        dispatch_async(dispatch_get_main_queue(),^{
            if(!pages){finished(@"试卷页码不完整或已变更，请重新打开整卷再导出。");return;}
            void (^save)(NSURL *)=^(NSURL *url){
                if(!url){finished(nil);return;}
                dispatch_async(worker,^{
                    NSString *error=WritePaper(pages,home,url);
                    dispatch_async(dispatch_get_main_queue(),^{
                        finished(error?:[NSString stringWithFormat:@"已导出整卷 PDF，共 %lu 页。",(unsigned long)pages.count]);
                    });
                });
            };
#ifdef SHITI_QA
            NSString *path=NSProcessInfo.processInfo.environment[@"SHITI_QA_ORIGINAL_PDF"];
            if(path.length){save([NSURL fileURLWithPath:path]);return;}
#endif
            NSSavePanel *panel=[NSSavePanel savePanel];
            panel.allowedContentTypes=@[UTTypePDF];
            panel.canCreateDirectories=YES;
            panel.message=@"按页码导出完整扫描件，包含卷头、手写答案和批改痕迹。";
            NSString *title=pages.firstObject[@"title"];
            if(![title isKindOfClass:NSString.class] || !title.length)title=@"试卷";
            NSCharacterSet *unsafe=[NSCharacterSet characterSetWithCharactersInString:@"/:\n\r"];
            title=[[title componentsSeparatedByCharactersInSet:unsafe] componentsJoinedByString:@"-"];
            panel.nameFieldStringValue=[title stringByAppendingString:@"-整卷.pdf"];
            [panel beginSheetModalForWindow:window completionHandler:^(NSModalResponse result){
                save(result==NSModalResponseOK?panel.URL:nil);
            }];
        });
    });
}
