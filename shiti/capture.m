#import <Foundation/Foundation.h>
#import <ImageCaptureCore/ImageCaptureCore.h>
#import <CommonCrypto/CommonDigest.h>
#import <math.h>
#import <stdio.h>

// The service receives only JSON device descriptions and short progress events.
// Never pass a serial number, driver log or file path to the WebView.
static void sendJSON(const char *prefix,id value) {
    NSData *json=[NSJSONSerialization dataWithJSONObject:value options:0 error:nil];
    if(!json)exit(5);
    fputs(prefix,stdout);
    fwrite(json.bytes,1,json.length,stdout);
    putchar('\n');
    fflush(stdout);
}

static NSDictionary *descriptor(ICDevice *d) {
    // The same device may be vended twice, even with the same location mask.
    BOOL network=[d.transportType isEqual:ICTransportTypeTCPIP] || (d.type & ICDeviceLocationTypeBonjour);
    NSString *transport=network?@"network":([d.transportType isEqual:ICTransportTypeUSB]?@"usb":@"local");
    NSString *key=d.persistentIDString;
    if(!key.length)key=d.UUIDString;
    if(!key.length)key=d.serialNumberString;
    if(!key.length)return nil; // A model name alone can't target a device in another process.
    NSData *identity=[[NSString stringWithFormat:@"%@:%@",transport,key] dataUsingEncoding:NSUTF8StringEncoding];
    unsigned char bytes[CC_SHA256_DIGEST_LENGTH];
    CC_SHA256(identity.bytes,(CC_LONG)identity.length,bytes);
    NSMutableString *token=[NSMutableString string];
    for(NSUInteger i=0;i<sizeof(bytes);i++)[token appendFormat:@"%02x",bytes[i]];
    NSString *name=d.name.length?d.name:@"扫描仪";
    if(name.length>128)name=[name substringWithRange:[name rangeOfComposedCharacterSequencesForRange:NSMakeRange(0,128)]];
    return @{@"id":token,@"name":name,@"transport":transport};
}

// Match the single-image bounds checked again on import by engine.py.
static BOOL fits(NSSize inches,NSUInteger dpi) {
    double w=ceil(inches.width*dpi), h=ceil(inches.height*dpi);
    return w>0 && h>0 && w<=12000 && h<=12000 && w*h<=45000000;
}
static NSUInteger resolutionFor(NSIndexSet *supported,NSSize inches) {
    NSUInteger best=0;
    for(NSUInteger dpi=[supported indexGreaterThanOrEqualToIndex:1];dpi!=NSNotFound;
        dpi=[supported indexGreaterThanIndex:dpi]){
        if(!fits(inches,dpi))break;
        if(!best || fabs((double)dpi-300)<=fabs((double)best-300))best=dpi;
        if(dpi>=300)break;
    }
    return best;
}
static NSSize inInches(ICScannerFunctionalUnit *unit) {
    CGFloat scale;
    switch(unit.measurementUnit){
        case ICScannerMeasurementUnitInches:scale=1;break;
        case ICScannerMeasurementUnitCentimeters:scale=2.54;break;
        case ICScannerMeasurementUnitPicas:scale=6;break;
        case ICScannerMeasurementUnitPoints:scale=72;break;
        case ICScannerMeasurementUnitTwips:scale=1440;break;
        case ICScannerMeasurementUnitPixels:scale=unit.resolution;break;
        default:return NSZeroSize;
    }
    NSSize size=unit.physicalSize;
    return scale>0?NSMakeSize(size.width/scale,size.height/scale):NSZeroSize;
}

@interface Capture:NSObject<ICDeviceBrowserDelegate,ICScannerDeviceDelegate>
@property(strong) ICDeviceBrowser *browser;
@property(strong) ICScannerDevice *scanner;
@property(copy) NSString *target;
@property(copy) NSDictionary *selected;
@property(strong) NSMutableDictionary<NSString*,NSDictionary*> *devices;
@property BOOL checking, opened, started, saved, closing, pending, selecting;
@property int result, lastPercent;
@end
@implementation Capture
- (void)event:(const char *)name {
    if(_checking)return;
    printf("scan:%s\n",name);
    fflush(stdout);
}
- (void)finish:(int)rc {
    if(_closing)return;
    _closing=YES;_result=rc;
    if(_scanner.hasOpenSession){
        [_scanner requestCloseSession];
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW,3*NSEC_PER_SEC),dispatch_get_main_queue(),^{exit(rc);});
    } else exit(rc);
}
- (void)start {
    _devices=[NSMutableDictionary dictionary];
    _browser=[ICDeviceBrowser new]; _browser.delegate=self;
    _browser.browsedDeviceTypeMask=(ICDeviceTypeMask)(ICDeviceTypeMaskScanner |
        (NSUInteger)ICDeviceLocationTypeMaskLocal | (NSUInteger)ICDeviceLocationTypeMaskBonjour);
    [_browser start];
    // moreComing and completion of local enumeration do not end Bonjour discovery.
    if(!_target){
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW,4*NSEC_PER_SEC),dispatch_get_main_queue(),^{
            sendJSON("",self.devices.allValues);
            [self finish:0];
        });
    }else{
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW,20*NSEC_PER_SEC),dispatch_get_main_queue(),^{
            if(!self.started)[self finish:self.scanner?8:1];
        });
    }
}
- (void)deviceBrowser:(ICDeviceBrowser*)browser didAddDevice:(ICDevice*)d moreComing:(BOOL)more {
    if(_scanner||_closing||![d isKindOfClass:ICScannerDevice.class])return;
    NSDictionary *item=descriptor(d);
    if(!item)return;
    if(!_target){_devices[item[@"id"]]=item;return;}
    if(![_target isEqual:item[@"id"]])return;
    _selected=item;
    [self event:"found"];
    _scanner=(ICScannerDevice*)d; _scanner.delegate=self;
    [_scanner requestOpenSession];
}
- (void)deviceBrowser:(ICDeviceBrowser*)browser didRemoveDevice:(ICDevice*)d moreGoing:(BOOL)more {
    if(d==_scanner)[self finish:1];
    NSString *key=descriptor(d)[@"id"];
    if(key)[_devices removeObjectForKey:key];
}
- (void)didRemoveDevice:(ICDevice*)d {if(d==_scanner)[self finish:1];}
- (void)device:(ICDevice*)d didCloseSessionWithError:(NSError*)err {exit(_closing?_result:1);}
- (void)waitForFlatbed {
    if(_pending||_closing||_started||!_opened)return;
    _pending=YES;
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW,NSEC_PER_SEC),dispatch_get_main_queue(),^{
        self.pending=NO;
        [self scan];
    });
}
- (void)device:(ICDevice*)d didOpenSessionWithError:(NSError*)err {
    if(err){NSLog(@"Open error %ld",(long)err.code);[self finish:2];return;}
    _opened=YES;
    [self event:"open"];
    // Epson reports an open session before the unit list exists. Requesting
    // a flatbed here can return ICReturnInvalidParam even on a flatbed-only device.
    [self waitForFlatbed];
}
- (void)deviceDidBecomeReady:(ICDevice*)d {
    [self waitForFlatbed];
}
- (void)scannerDevice:(ICScannerDevice*)s didSelectFunctionalUnit:(ICScannerFunctionalUnit*)unit error:(NSError*)err {
    if(!_opened||_closing||_started)return;
    if(err)_selecting=NO;
    [self waitForFlatbed];
}
- (void)scannerDeviceDidBecomeAvailable:(ICScannerDevice*)s {}
- (void)device:(ICDevice*)device didReceiveStatusInformation:(NSDictionary<ICDeviceStatus,id>*)status {
    if(_closing||_saved||_lastPercent||device!=_scanner)return;
    NSString *name=status[ICStatusNotificationKey];
    if([name isEqual:ICScannerStatusWarmingUp])[self event:_started?"warming":"initializing"];
    if([name isEqual:ICScannerStatusWarmUpDone])[self event:_started?"started":"open"];
}
- (void)reportProgress {
    if(_closing||_saved)return;
    ICScannerFunctionalUnit *unit=_scanner.selectedFunctionalUnit;
    if(unit.scanInProgress){
        CGFloat value=unit.scanProgressPercentDone;
        if(isfinite(value)&&value>=1&&value<=100&&(int)value>_lastPercent){
            _lastPercent=(int)value;
            printf("scan:%d\n",_lastPercent);
            fflush(stdout);
        }
    }
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW,250*NSEC_PER_MSEC),dispatch_get_main_queue(),^{[self reportProgress];});
}
- (void)scan {
    if(_started||_closing||!_opened||!_scanner.hasOpenSession)return;
    ICScannerFunctionalUnit *f=_scanner.selectedFunctionalUnit;
    if(!f||f.type!=ICScannerFunctionalUnitTypeFlatbed){
        NSArray *units=_scanner.availableFunctionalUnitTypes;
        if(units.count && ![units containsObject:@(ICScannerFunctionalUnitTypeFlatbed)]){[self finish:6];return;}
        if(units.count && !_selecting){
            _selecting=YES;
            [_scanner requestSelectFunctionalUnit:ICScannerFunctionalUnitTypeFlatbed];
        }
        [self waitForFlatbed];return;
    }
    if(!(f.state & ICScannerFunctionalUnitStateReady)){[self waitForFlatbed];return;}
    _started=YES;
    if([f.supportedMeasurementUnits containsIndex:ICScannerMeasurementUnitInches])
        f.measurementUnit=ICScannerMeasurementUnitInches;
    f.pixelDataType=ICScannerPixelDataTypeRGB;
    if([f.supportedBitDepths containsIndex:8])f.bitDepth=ICScannerBitDepth8Bits;
    else if([f.supportedBitDepths containsIndex:16])f.bitDepth=ICScannerBitDepth16Bits;
    NSIndexSet *supported=f.supportedResolutions.count?f.supportedResolutions:f.preferredResolutions;
    NSUInteger dpi=supported.count?resolutionFor(supported,inInches(f)):f.resolution;
    if(!dpi){[self finish:3];return;}
    f.resolution=dpi;
    NSSize dim=f.physicalSize;
    if(!fits(inInches(f),f.resolution)){[self finish:3];return;}
    f.scanArea=NSMakeRect(0,0,dim.width,dim.height);
    if(f.pixelDataType!=ICScannerPixelDataTypeRGB || (f.bitDepth!=8 && f.bitDepth!=16)){
        [self finish:7];return;
    }
    _scanner.transferMode=ICScannerTransferModeFileBased;
    for(NSString *uti in @[@"public.tiff",@"public.png",@"public.jpeg"]){
        _scanner.documentUTI=uti;
        if([_scanner.documentUTI isEqual:uti])break;
    }
    if(_scanner.selectedFunctionalUnit!=f || f.type!=ICScannerFunctionalUnitTypeFlatbed){[self finish:6];return;}
    NSMutableDictionary *settings=[_selected mutableCopy];
    settings[@"dpi"]=@(f.resolution);
    settings[@"depth"]=@(f.bitDepth);
    sendJSON(_checking?"":"scan:settings:",settings);
    if(_checking){[self finish:0];return;}
    _scanner.downloadsDirectory=[NSURL fileURLWithPath:[NSFileManager.defaultManager.currentDirectoryPath stringByAppendingPathComponent:@"originals"] isDirectory:YES];
    _scanner.documentName=[NSString stringWithFormat:@"Scan-%lld",(long long)NSDate.date.timeIntervalSince1970];
    [self event:"started"];
    [_scanner requestScan];
    [self reportProgress];
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW,100*NSEC_PER_SEC),dispatch_get_main_queue(),^{if(!self.closing){[self.scanner cancelScan];[self finish:4];}});
}
- (void)scannerDevice:(ICScannerDevice*)s didScanToURL:(NSURL*)url {
    _saved=YES;[self event:"received"];
}
- (void)scannerDevice:(ICScannerDevice*)s didCompleteScanWithError:(NSError*)err {
    if(err)NSLog(@"Scan error %ld",(long)err.code);
    [self finish:err||!_saved?5:0];
}
- (void)device:(ICDevice*)d didEncounterError:(NSError*)err {NSLog(@"Device error %ld",(long)err.code);}
@end
int main(int argc,const char **argv){@autoreleasepool{
    Capture *c=[Capture new];
    if(argc==3 && (!strcmp(argv[1],"--check")||!strcmp(argv[1],"--scan")) && strlen(argv[2])==64){
        c.target=[NSString stringWithUTF8String:argv[2]];
        c.checking=!strcmp(argv[1],"--check");
    }else if(argc!=2||strcmp(argv[1],"--list"))return 64;
    [c start];
    [[NSRunLoop mainRunLoop]run];
    return 1;
}}
