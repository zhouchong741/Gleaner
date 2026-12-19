// Draw the two folded sheets and tick in the coordinate system of the web logo.
#import <Cocoa/Cocoa.h>

static NSColor *rgb(unsigned c) {
    return [NSColor colorWithSRGBRed:((c >> 16) & 255)/255.0
                              green:((c >> 8) & 255)/255.0 blue:(c & 255)/255.0 alpha:1];
}
static void rotate(CGContextRef ctx, double x, double y, double degrees) {
    CGContextTranslateCTM(ctx, x, y);
    CGContextRotateCTM(ctx, (degrees*M_PI)/180.);
    CGContextTranslateCTM(ctx, -x, -y);
}
static void paint(int pixels, NSString *out) {
    NSBitmapImageRep *bitmap = [[NSBitmapImageRep alloc] initWithBitmapDataPlanes:NULL
       pixelsWide:pixels pixelsHigh:pixels bitsPerSample:8 samplesPerPixel:4
       hasAlpha:YES isPlanar:NO colorSpaceName:NSDeviceRGBColorSpace bytesPerRow:0 bitsPerPixel:0];
    [NSGraphicsContext saveGraphicsState];
    NSGraphicsContext.currentContext = [NSGraphicsContext graphicsContextWithBitmapImageRep:bitmap];
    CGContextRef ctx = NSGraphicsContext.currentContext.CGContext;
    CGContextTranslateCTM(ctx, 0, pixels);
    CGContextScaleCTM(ctx, pixels/1024., -pixels/1024.);
    NSBezierPath *base = [NSBezierPath bezierPathWithRoundedRect:NSMakeRect(96,96,832,832) xRadius:191 yRadius:191];
    CGContextSaveGState(ctx);
    CGContextSetShadowWithColor(ctx, CGSizeMake(0,-pixels*.015), pixels*.025, [rgb(0x281b68) colorWithAlphaComponent:.23].CGColor);
    [NSColor.whiteColor setFill];
    [base fill];
    CGContextRestoreGState(ctx);
    [[[NSGradient alloc] initWithStartingColor:rgb(0xffffff) endingColor:rgb(0xefedff)]
        drawInBezierPath:base angle:65];
    CGContextTranslateCTM(ctx, 162,170);
    CGContextScaleCTM(ctx, 16.1,16.1);
    CGContextSaveGState(ctx);
    rotate(ctx,18,23,-12);
    [rgb(0xb9adfd) setFill];
    [[NSBezierPath bezierPathWithRoundedRect:NSMakeRect(4,6,28,34) xRadius:7 yRadius:7] fill];
    CGContextRestoreGState(ctx);
    CGContextSaveGState(ctx);
    rotate(ctx,24,20,5);
    NSBezierPath *front = [NSBezierPath bezierPathWithRoundedRect:NSMakeRect(9,3,30,35) xRadius:7.5 yRadius:7.5];
    [[[NSGradient alloc] initWithStartingColor:rgb(0x9688ff) endingColor:rgb(0x5a43de)]
        drawInBezierPath:front angle:45];
    CGContextRestoreGState(ctx);
    NSBezierPath *tick = [NSBezierPath bezierPath];
    [tick moveToPoint:NSMakePoint(16,19)];
    [tick lineToPoint:NSMakePoint(21.1,24.6)];
    [tick lineToPoint:NSMakePoint(31.5,14)];
    tick.lineWidth = 3.8;
    tick.lineCapStyle = NSLineCapStyleRound;
    tick.lineJoinStyle = NSLineJoinStyleRound;
    [NSColor.whiteColor setStroke];
    [tick stroke];
    [NSGraphicsContext restoreGraphicsState];
    NSData *image = [bitmap representationUsingType:NSBitmapImageFileTypePNG properties:@{}];
    if (![image writeToFile:out atomically:YES]) exit(1);
}
int main(int argc, const char **argv) {
    @autoreleasepool {
        if (argc != 2) return 1;
        for (NSNumber *size in @[@16,@32,@128,@256,@512]) {
            for (int factor=1; factor<=2; ++factor) {
                NSString *name = [NSString stringWithFormat:@"icon_%@x%@%@.png",size,size,(factor==2?@"@2x":@"")];
                paint(size.intValue*factor, [@(argv[1]) stringByAppendingPathComponent:name]);
            }
        }
    }
}
