#import "Keys.h"
#import <Security/Security.h>
#import <sys/socket.h>
#import <fcntl.h>
#import <unistd.h>

static NSDictionary *KeyQuery(void) {
#ifdef SHITI_QA
    static NSString *service;
    static dispatch_once_t once;
    dispatch_once(&once,^{service=[@"local.paper.shiti.check." stringByAppendingString:NSUUID.UUID.UUIDString];});
#else
    NSString *service=@"local.paper.shiti.deepseek";
#endif
    return @{(__bridge id)kSecClass:(__bridge id)kSecClassGenericPassword,
             (__bridge id)kSecAttrService:service, (__bridge id)kSecAttrAccount:@"DeepSeek API Key"};
}

static OSStatus KeyRead(NSString **value) {
    NSMutableDictionary *query=KeyQuery().mutableCopy;
    // A status check requests no password bytes and cannot release a key to WebKit.
    if(!value)return SecItemCopyMatching((__bridge CFDictionaryRef)query,NULL);
    query[(__bridge id)kSecReturnData]=@YES;
    CFTypeRef data=NULL;
    OSStatus err=SecItemCopyMatching((__bridge CFDictionaryRef)query,&data);
    NSData *bytes=CFBridgingRelease(data);
    if(!err) {
        *value=[[NSString alloc] initWithData:bytes encoding:NSUTF8StringEncoding];
        if(!(*value).length)return errSecDecode;
    }
    return err;
}
static OSStatus KeySave(NSString *value) {
    NSMutableDictionary *record=KeyQuery().mutableCopy;
    NSDictionary *changes=@{(__bridge id)kSecValueData:[value dataUsingEncoding:NSUTF8StringEncoding],
                             (__bridge id)kSecAttrLabel:@"拾题 · DeepSeek API Key"};
    [record addEntriesFromDictionary:changes];
    OSStatus err=SecItemAdd((__bridge CFDictionaryRef)record,NULL);
    if(err==errSecDuplicateItem)
        err=SecItemUpdate((__bridge CFDictionaryRef)KeyQuery(),(__bridge CFDictionaryRef)changes);
    return err;
}
static OSStatus KeyRemove(void) {
    return SecItemDelete((__bridge CFDictionaryRef)KeyQuery());
}
static BOOL KeyFormat(NSString *text) {
    if(text.length<8 || text.length>1024)return NO;
    for(NSUInteger i=0;i<text.length;i++) {
        unichar c=[text characterAtIndex:i];
        if(c<33||c>126)return NO;
    }
    return YES;
}

@implementation ShitiKeys {
    __weak NSWindow *_window;
    __weak WKWebView *_web;
    dispatch_source_t _channel;
    dispatch_queue_t _queue;
    int _fd;
    BOOL _editing;
}
- (instancetype)initWithWindow:(NSWindow *)window web:(WKWebView *)web {
    if((self=[super init])) {
        _window=window;
        _web=web;
        _fd=-1;
        _queue=dispatch_queue_create("local.paper.shiti.keychain",DISPATCH_QUEUE_SERIAL);
    }
    return self;
}
- (void)notify:(OSStatus)err message:(NSString *)msg {
    NSString *state=err==errSecSuccess?@"saved":(err==errSecItemNotFound?@"empty":@"error");
    [_web callAsyncJavaScript:@"window.shitiKeyStatus?.(state,message);return true"
        arguments:@{@"state":state,@"message":msg?:@""} inFrame:nil inContentWorld:WKContentWorld.pageWorld completionHandler:nil];
}
- (void)status {
    dispatch_async(_queue,^{
        OSStatus err=KeyRead(NULL);
        dispatch_async(dispatch_get_main_queue(),^{[self notify:err message:nil];});
    });
}
- (void)close {
    if(_channel)dispatch_source_cancel(_channel);
    _channel=nil;
    _fd=-1;
}
- (void)respond:(NSDictionary *)response {
    if(_fd<0)return;
    NSMutableData *line=[[NSJSONSerialization dataWithJSONObject:response options:0 error:nil] mutableCopy];
    [line appendBytes:"\n" length:1];
    // A small bounded message to the single pending reader. Never write to
    // stdout or to the HTTP server's normal request/response path.
    if(send(_fd,line.bytes,line.length,MSG_DONTWAIT)!=(ssize_t)line.length)[self close];
}
- (NSFileHandle *)newChildChannel {
    int pair[2];
    if(socketpair(AF_UNIX,SOCK_STREAM,0,pair)!=0)return nil;
    _fd=pair[0];
    int yes=1;
    setsockopt(_fd,SOL_SOCKET,SO_NOSIGPIPE,&yes,sizeof(yes));
    fcntl(_fd,F_SETFD,FD_CLOEXEC);
    int fd=_fd;
    _channel=dispatch_source_create(DISPATCH_SOURCE_TYPE_READ,fd,0,dispatch_get_main_queue());
    __weak ShitiKeys *weakSelf=self;
    dispatch_source_set_event_handler(_channel,^{
        ShitiKeys *owner=weakSelf;
        char message=0;
        if(recv(fd,&message,1,MSG_DONTWAIT)!=1 || message!='K'){[owner close];return;}
        [owner requestKey];
    });
    dispatch_source_set_cancel_handler(_channel,^{close(fd);});
    dispatch_resume(_channel);
    return [[NSFileHandle alloc] initWithFileDescriptor:pair[1] closeOnDealloc:YES];
}
- (void)requestKey {
    if(_editing){[self respond:@{@"cancelled":@YES}];return;}
    _editing=YES;
    dispatch_async(_queue,^{
        NSString *key=nil;
        OSStatus err=KeyRead(&key);
        dispatch_async(dispatch_get_main_queue(),^{
            if(err==errSecItemNotFound && !self->_window.attachedSheet){
                [self promptForRecognition:YES error:nil];
                return;
            }
            self->_editing=NO;
            if(err || !KeyFormat(key)) [self respond:@{@"error":@YES}];
            else [self respond:@{@"key":key}];
        });
    });
}
- (void)edit {
    if(_editing || _window.attachedSheet)return;
    _editing=YES;
    [self promptForRecognition:NO error:nil];
}
- (void)promptForRecognition:(BOOL)recognition error:(NSString *)error {
    if(_window.miniaturized)[_window deminiaturize:nil];
    [_window makeKeyAndOrderFront:nil];
    [NSApp activate];
    NSAlert *panel=[NSAlert new];
    panel.messageText=@"DeepSeek API Key";
    panel.informativeText=error ?: (recognition ?
        @"本次识别会把核对过的试题正文发送给 DeepSeek，按用量计费。" :
        @"粘贴你的 API Key。保存到这台 Mac 的钥匙串后，识别试卷时会自动读取。保存时不会向 DeepSeek 发送请求。");
    NSSecureTextField *field=[[NSSecureTextField alloc] initWithFrame:NSMakeRect(0,0,342,28)];
    field.placeholderString=@"请输入或粘贴 API Key";
    field.accessibilityLabel=@"DeepSeek API Key";
    field.cell.scrollable=YES;
    field.usesSingleLineMode=YES;
    panel.accessoryView=field;
    panel.showsSuppressionButton=recognition;
    if(recognition){
        panel.suppressionButton.title=@"保存到本机钥匙串，供下次识别使用";
        panel.suppressionButton.state=NSControlStateValueOff;
    }
    [panel addButtonWithTitle:recognition?@"开始识别":@"保存"];
    [panel addButtonWithTitle:@"取消"];
    panel.window.initialFirstResponder=field;
    [panel beginSheetModalForWindow:_window completionHandler:^(NSModalResponse result){
        BOOL remember=!recognition||panel.suppressionButton.state==NSControlStateValueOn;
        NSString *value=[field.stringValue stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet];
        field.stringValue=@"";
        if(result!=NSAlertFirstButtonReturn){
            self->_editing=NO;
            if(recognition)[self respond:@{@"cancelled":@YES}];
            return;
        }
        if(!KeyFormat(value)){
            [self promptForRecognition:recognition error:@"请填写完整的 API Key，长度为 8 至 1024 个字符。密钥中不能包含空格、换行或中文。"];
            return;
        }
        if(!remember){
            self->_editing=NO;
            [self respond:@{@"key":value}];
            return;
        }
        dispatch_async(self->_queue,^{
            OSStatus err=KeySave(value);
#ifdef SHITI_QA
            if(!err){
                NSString *roundtrip=nil;
                if(KeyRead(&roundtrip) || ![roundtrip isEqual:value] || KeyRead(NULL))err=errSecDecode;
            }
            fprintf(stderr,"Synthetic key roundtrip: %d\n",(int)err);
#endif
            dispatch_async(dispatch_get_main_queue(),^{
                self->_editing=NO;
                [self notify:err message:err?@"保存失败，请检查登录钥匙串是否已解锁。":@"API Key 已保存到本机钥匙串"];
                if(recognition)[self respond:err?@{@"error":@YES}:@{@"key":value}];
            });
        });
    }];
#ifdef SHITI_QA
    if([NSProcessInfo.processInfo.environment[@"SHITI_QA_KEYS"] isEqual:@"1"]){
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW,400*NSEC_PER_MSEC),dispatch_get_main_queue(),^{
            if(![field isKindOfClass:NSSecureTextField.class] || !field.window.visible)exit(7);
            field.stringValue=NSUUID.UUID.UUIDString;
            [panel.buttons.firstObject performClick:nil];
        });
    }
#endif
}
- (void)confirmDeletion {
    if(_editing||_window.attachedSheet)return;
    _editing=YES;
    NSAlert *panel=[NSAlert new];
    panel.messageText=@"删除保存的 DeepSeek API Key？";
    panel.informativeText=@"只会移除本机钥匙串里的密钥。已有试卷和错题会保留，下次识别时需要重新填写。";
    [panel addButtonWithTitle:@"取消"];
    [panel addButtonWithTitle:@"删除"].hasDestructiveAction=YES;
    [panel beginSheetModalForWindow:_window completionHandler:^(NSModalResponse result){
        if(result!=NSAlertSecondButtonReturn){self->_editing=NO;return;}
        dispatch_async(self->_queue,^{
            OSStatus err=KeyRemove();
#ifdef SHITI_QA
            if(!err && KeyRead(NULL)!=errSecItemNotFound)exit(8);
#endif
            if(err==errSecSuccess)err=errSecItemNotFound;
            dispatch_async(dispatch_get_main_queue(),^{
                self->_editing=NO;
                [self notify:err message:err==errSecItemNotFound?@"已删除本机密钥":@"删除失败，请检查钥匙串权限。"];
            });
        });
    }];
#ifdef SHITI_QA
    if([NSProcessInfo.processInfo.environment[@"SHITI_QA_KEYS"] isEqual:@"1"]){
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW,400*NSEC_PER_MSEC),dispatch_get_main_queue(),^{
            [panel.buttons.lastObject performClick:nil];
        });
    }
#endif
}
@end
