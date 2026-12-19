// Offline driver contract test. Compile on macOS with:
// clang -fobjc-arc -framework Foundation -framework ImageCaptureCore flatbed-test.m -o /tmp/flatbed-test
#define main captureWorkerMain
#import "../capture.m"
#undef main
#include <assert.h>

@interface FakeUnit:NSObject
@property ICScannerFunctionalUnitType type;
@property ICScannerFunctionalUnitState state;
@end
@implementation FakeUnit
@end

@interface FakeDevice:NSObject
@property BOOL hasOpenSession;
@property(strong) NSArray *availableFunctionalUnitTypes;
@property(strong) FakeUnit *selectedFunctionalUnit;
@property NSUInteger selections;
@end
@implementation FakeDevice
- (void)requestSelectFunctionalUnit:(ICScannerFunctionalUnitType)type {
    assert(type==ICScannerFunctionalUnitTypeFlatbed);
    ++_selections;
}
- (void)requestScan {abort();}
@end

@interface Harness:Capture
@end
@implementation Harness
- (void)finish:(int)rc { self.result=rc;self.closing=YES; }
- (void)waitForFlatbed {} // drive callbacks explicitly
@end

int main(void){@autoreleasepool{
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
