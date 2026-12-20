// Offline driver contract test. Compile on macOS with:
// clang -fobjc-arc -framework Foundation -framework ImageCaptureCore flatbed-test.m -o /tmp/flatbed-test
#define main captureWorkerMain
#import "../capture.m"
#undef main
#include <assert.h>

@interface FakeUnit:NSObject
@property ICScannerFunctionalUnitType type;
@property ICScannerFunctionalUnitState state;
@property ICScannerMeasurementUnit measurementUnit;
@property NSSize physicalSize;
@property NSRect scanArea;
@property NSUInteger resolution,bitDepth,pixelDataType;
@property(strong) NSIndexSet *supportedResolutions,*supportedBitDepths,*supportedMeasurementUnits;
@end
@implementation FakeUnit
@end

@interface FakeDevice:NSObject
@property BOOL hasOpenSession;
@property(strong) NSArray *availableFunctionalUnitTypes;
@property(strong) FakeUnit *selectedFunctionalUnit;
@property NSUInteger selections;
@property NSUInteger transferMode;
@property(copy) NSString *documentUTI;
@end
@implementation FakeDevice
- (void)requestSelectFunctionalUnit:(ICScannerFunctionalUnitType)type {
    assert(type==ICScannerFunctionalUnitTypeFlatbed);
    ++_selections;
}
- (void)requestScan {abort();}
@end

@interface TimedHarness:Capture
@property NSUInteger finishes;
@end
@implementation TimedHarness
- (void)finish:(int)rc { ++_finishes;self.result=rc;self.closing=YES; }
@end

@interface Harness:TimedHarness
@end
@implementation Harness
- (void)waitForFlatbed {} // drive callbacks explicitly
@end

static void testConnection(void) {
    FakeDevice *dev=[FakeDevice new];
    FakeUnit *unit=[FakeUnit new];
    unit.type=ICScannerFunctionalUnitTypeFlatbed;
    unit.measurementUnit=ICScannerMeasurementUnitInches;
    unit.supportedResolutions=[NSIndexSet indexSetWithIndex:300];
    unit.supportedBitDepths=[NSIndexSet indexSetWithIndex:8];
    TimedHarness *fast=[TimedHarness new], *silent=[TimedHarness new];
    for(TimedHarness *test in @[fast,silent]){
        test.scanner=(id)dev;test.checking=YES;test.selected=@{};
        [test device:(id)dev didOpenSessionWithError:nil];
    }
    [NSRunLoop.mainRunLoop runUntilDate:[NSDate dateWithTimeIntervalSinceNow:0.02]];
    dev.hasOpenSession=YES;
    dev.selectedFunctionalUnit=unit;
    unit.state=ICScannerFunctionalUnitStateReady;
    [fast deviceDidBecomeReady:(id)dev];
    [NSRunLoop.mainRunLoop runUntilDate:[NSDate dateWithTimeIntervalSinceNow:0.02]];
    assert(!fast.started&&!fast.closing&&!dev.selections); // still missing physical size
    unit.physicalSize=NSMakeSize(8.5,11.7);
    [fast deviceDidBecomeReady:(id)dev];
    [fast scannerDevice:(id)dev didSelectFunctionalUnit:(id)unit error:nil];
    [NSRunLoop.mainRunLoop runUntilDate:[NSDate dateWithTimeIntervalSinceNow:0.15]];
    assert(fast.finishes==1 && fast.result==0 && !silent.started);
    assert(unit.resolution==300 && unit.bitDepth==8 && unit.pixelDataType==ICScannerPixelDataTypeRGB);
    [NSRunLoop.mainRunLoop runUntilDate:[NSDate dateWithTimeIntervalSinceNow:1.1]];
    assert(fast.finishes==1 && silent.finishes==1 && silent.result==0);
    puts("PASS check-only readiness, incomplete capabilities, duplicate events and timer fallback");
}

static void testDiscovery(void) {
    Harness *empty=[Harness new], *first=[Harness new], *saved=[Harness new];
    [empty beginListing];
    [first beginListing];
    saved.preferred=@"wifi";
    [saved beginListing];
    for(Harness *list in @[first,saved]){
        list.devices[@"usb"]=@{};
        [list updateListTimer];
    }
    assert(first.listTimer && !saved.listTimer);
    NSTimer *timer=first.listTimer;
    first.devices[@"wifi"]=@{};
    [first updateListTimer];
    assert(timer==first.listTimer); // extra arrivals don't push the deadline back
    saved.devices[@"wifi"]=@{};
    [saved updateListTimer];
    assert(saved.listTimer);
    [saved.devices removeObjectForKey:@"wifi"];
    [saved updateListTimer];
    [NSRunLoop.mainRunLoop runUntilDate:[NSDate dateWithTimeIntervalSinceNow:0.5]];
    assert(first.closing && first.devices.count==2 && !saved.closing && !empty.closing);
    saved.devices[@"wifi"]=@{};
    [saved updateListTimer];
    [NSRunLoop.mainRunLoop runUntilDate:[NSDate dateWithTimeIntervalSinceNow:0.5]];
    assert(saved.closing && !empty.closing);
    [NSRunLoop.mainRunLoop runUntilDate:[NSDate dateWithTimeIntervalSinceNow:3.3]];
    assert(empty.closing && !empty.devices.count);
    puts("PASS scanner coalescing, delayed preference, disconnect and empty timeout");
}

int main(void){@autoreleasepool{
    testConnection();
    testDiscovery();
    NSMutableIndexSet *supported=[NSMutableIndexSet indexSetWithIndex:600];
    NSSize a4=NSMakeSize(8.5,11.7),a3=NSMakeSize(11.7,16.54);
    assert(resolutionFor(supported,a4)==600);
    assert(resolutionFor(supported,a3)==0);
    [supported addIndex:240];
    assert(resolutionFor(supported,a3)==240);
    [supported addIndex:300];
    assert(resolutionFor(supported,a3)==300);
    assert(resolutionFor(supported,a4)==300);
    assert(!fits(NSMakeSize(NAN,11),300));
    assert(!fits(NSMakeSize(0,12),300));
    assert(!fits(NSMakeSize(2,41),300));

    FakeDevice *dev=[FakeDevice new];dev.hasOpenSession=YES;
    Harness *worker=[Harness new];worker.scanner=(id)dev;worker.checking=YES;
    [worker device:(id)dev didOpenSessionWithError:nil];
    [worker scan];
    assert(!worker.closing&&!worker.started&&!dev.selections);
    dev.selectedFunctionalUnit=[FakeUnit new];
    dev.selectedFunctionalUnit.type=ICScannerFunctionalUnitTypeDocumentFeeder;
    dev.selectedFunctionalUnit.state=ICScannerFunctionalUnitStateReady;
    dev.availableFunctionalUnitTypes=@[@(ICScannerFunctionalUnitTypeDocumentFeeder),@(ICScannerFunctionalUnitTypeFlatbed)];
    [worker scan];[worker scan];
    assert(dev.selections==1&&!worker.started&&!worker.closing);
    dev.availableFunctionalUnitTypes=@[@(ICScannerFunctionalUnitTypeDocumentFeeder)];
    [worker scan];
    assert(worker.closing&&worker.result==6&&!worker.started);
    puts("PASS flatbed selection, deferred capabilities, feeder exclusion and DPI limits");
    return 0;
}}
