// Included only in the development QA target, never in the installed app.
- (void)testSnapshot:(NSString *)name {
    NSString *folder=NSProcessInfo.processInfo.environment[@"SHITI_QA_DIR"];
    if([name containsString:@"/"]||!folder.length)return;
    [self.web takeSnapshotWithConfiguration:nil completionHandler:^(NSImage *image,NSError *error){
        if (!image) return;
        NSBitmapImageRep *bitmap=[NSBitmapImageRep imageRepWithData:image.TIFFRepresentation];
        [[bitmap representationUsingType:NSBitmapImageFileTypePNG properties:@{}]
          writeToFile:[folder stringByAppendingPathComponent:[name stringByAppendingPathExtension:@"png"]] atomically:YES];
    }];
}
- (void)runTest {
    NSDictionary *env=NSProcessInfo.processInfo.environment;
    NSString *javascript=[NSString stringWithContentsOfFile:env[@"SHITI_QA_SCRIPT"] encoding:NSUTF8StringEncoding error:nil];
    if(!javascript)return;
    fprintf(stderr,"Native window %d, regular Dock policy %d, own service %d\n",self.window.visible,NSApp.activationPolicy==NSApplicationActivationPolicyRegular,self.owned);
    if(!self.owned){exit(2);}
    [self.web callAsyncJavaScript:javascript arguments:@{} inFrame:nil inContentWorld:WKContentWorld.pageWorld
        completionHandler:^(id value,NSError *error){
        if(error || ![value isEqual:@"OK"]){
            fprintf(stderr,"CHECK FAILED code=%ld result=%s\n",(long)error.code, [value isKindOfClass:NSString.class]?[value UTF8String]:"missing");
            [self testSnapshot:@"failure"];
            dispatch_after(dispatch_time(DISPATCH_TIME_NOW,NSEC_PER_SEC),dispatch_get_main_queue(),^{exit(3);});
            return;
        }
        fprintf(stderr,"PASS native window checks\n");
        self.testCloseButton=1;
        [self.window performClose:nil];
        if(!self.window.visible||self.testCloseButton)exit(6);
        self.testCloseButton=2;
        [self.window performClose:nil];
        NSDate *deadline=[NSDate dateWithTimeIntervalSinceNow:8];
        while(self.closing && deadline.timeIntervalSinceNow>0)
            [NSRunLoop.mainRunLoop runUntilDate:[NSDate dateWithTimeIntervalSinceNow:.02]];
        if(self.window.visible)exit(4);
        [self applicationShouldHandleReopen:NSApp hasVisibleWindows:NO];
        if(!self.window.visible)exit(5);
        fprintf(stderr,"PASS close and Dock reopen\n");
        self.testCloseButton=1;
        if([self applicationShouldTerminate:NSApp]!=NSTerminateCancel||self.testCloseButton||self.closing)exit(7);
        fprintf(stderr,"PASS cancel close and cancel quit\n");
        self.testCloseButton=2;
        [NSApp terminate:nil];
    }];
}
