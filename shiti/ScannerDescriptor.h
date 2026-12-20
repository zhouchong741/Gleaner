#import <ImageCaptureCore/ImageCaptureCore.h>
#import <CommonCrypto/CommonDigest.h>

// The discovery worker and the host must agree on the ID of each transport.
static NSDictionary *ShitiScannerDescriptor(ICDevice *d) {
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
