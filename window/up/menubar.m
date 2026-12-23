// What a menu bar app needs that Vow does not have yet: no Dock icon, no window when it opens, an icon that
// changes, opening at login, and quitting. Every decision about them is made in main.vow and face.vow.
// It finds the item by the name Vow's own code gives it (`status`), so check this when VOW_REF moves.
#import <Cocoa/Cocoa.h>
#import <ServiceManagement/ServiceManagement.h>

static NSStatusItem *menuBarItem(void) {
    id app = NSApp.delegate;
    return [app respondsToSelector:@selector(status)] ? [app valueForKey:@"status"] : nil;
}

static BOOL openedAtLogin(void) {
    NSAppleEventDescriptor *event = NSAppleEventManager.sharedAppleEventManager.currentAppleEvent;
    return event.eventID == kAEOpenApplication
        && [event paramDescriptorForKeyword:keyAEPropData].enumCodeValue == keyAELaunchedAsLogInItem;
}

// The window is still there, for when the menu bar is too full to show the item: opening the app again brings it up.
static void openQuietly(BOOL atLogin) {
    for (NSWindow *w in NSApp.windows) if (w.styleMask & NSWindowStyleMaskTitled) [w orderOut:nil];
    if (atLogin) return;
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, NSEC_PER_SEC), dispatch_get_main_queue(), ^{      // macOS places the item first
        [menuBarItem().button performClick:nil];
    });
}

__attribute__((constructor)) static void listen_for_launch(void) {
    NSNotificationCenter *centre = NSNotificationCenter.defaultCenter;
    [centre addObserverForName:NSApplicationWillFinishLaunchingNotification object:nil queue:nil usingBlock:^(NSNotification *n) {
        NSApp.activationPolicy = NSApplicationActivationPolicyAccessory;
    }];
    [centre addObserverForName:NSApplicationDidFinishLaunchingNotification object:nil queue:nil usingBlock:^(NSNotification *n) {
        BOOL atLogin = openedAtLogin();
        dispatch_async(dispatch_get_main_queue(), ^{ openQuietly(atLogin); });      // after Vow has made the window
    }];
}

// The logo in one colour, 18 points square: the open ring, drawn as far as `fill`, and the arrow out of it.
static NSImage *logo(double fill, bool dot) {
    NSImage *image = [NSImage imageWithSize:NSMakeSize(18, 18) flipped:NO drawingHandler:^BOOL(NSRect r) {
        NSPoint middle = NSMakePoint(9, 7.6);
        const CGFloat from = 130, sweep = 280;                                  // anticlockwise from the left of the gap
        void (^ring)(double, CGFloat) = ^(double part, CGFloat strength) {
            NSBezierPath *path = [NSBezierPath bezierPath];
            path.lineWidth = 1.9;
            [path appendBezierPathWithArcWithCenter:middle radius:6.2 startAngle:from endAngle:from + sweep * part];
            [[NSColor colorWithWhite:0 alpha:strength] setStroke];
            [path stroke];
        };
        ring(1, 0.35);
        if (fill > 0) ring(MIN(fill, 1), 1);
        NSBezierPath *arrow = [NSBezierPath bezierPath];
        arrow.lineWidth = 1.9;
        [arrow moveToPoint:NSMakePoint(9, 6)]; [arrow lineToPoint:NSMakePoint(9, 16)];
        [arrow moveToPoint:NSMakePoint(6.2, 13.4)]; [arrow lineToPoint:NSMakePoint(9, 16.2)]; [arrow lineToPoint:NSMakePoint(11.8, 13.4)];
        [[NSColor colorWithWhite:0 alpha:fill > 0 ? 1 : 0.35] setStroke];
        [arrow stroke];
        if (dot) { [NSColor.blackColor setFill]; [[NSBezierPath bezierPathWithOvalInRect:NSMakeRect(13.6, 13.2, 4.4, 4.4)] fill]; }
        return YES;
    }];
    image.template = YES;                                                       // macOS gives it the menu bar's colour
    return image;
}

void up_icon(double fill, bool dot) {
    dispatch_async(dispatch_get_main_queue(), ^{ menuBarItem().button.image = logo(fill, dot); });
}

bool up_opens_at_login(void) { return SMAppService.mainAppService.status == SMAppServiceStatusEnabled; }

void up_open_at_login(bool on) {
    NSError *why = nil;
    BOOL done = on ? [SMAppService.mainAppService registerAndReturnError:&why] : [SMAppService.mainAppService unregisterAndReturnError:&why];
    if (!done) NSLog(@"up: open at login: %@", why);
}

void up_quit(void) { dispatch_async(dispatch_get_main_queue(), ^{ [NSApp terminate:nil]; }); }
