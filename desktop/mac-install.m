// Build-time only. Draw a two-step guide and arrange Finder icons without
// launching Finder, changing its preferences or shipping an installer helper.
#import <AppKit/AppKit.h>
#import <CoreServices/CoreServices.h>
#import <libkern/OSByteOrder.h>

enum { width = 680, height = 408, titleBar = 32, left = 152, right = 528, centerY = 170 };

static NSColor *color(unsigned hex) {
    return [NSColor colorWithSRGBRed:(hex >> 16) / 255.0 green:((hex >> 8) & 255) / 255.0
                               blue:(hex & 255) / 255.0 alpha:1];
}

static void line(NSString *s, CGFloat y, CGFloat size, NSFontWeight weight, unsigned ink) {
    NSDictionary *style = @{NSFontAttributeName: [NSFont systemFontOfSize:size weight:weight],
                             NSForegroundColorAttributeName: color(ink)};
    NSSize box = [s sizeWithAttributes:style];
    if (box.width > width - 32) abort();
    [s drawAtPoint:NSMakePoint((width - box.width) / 2, height - y - box.height / 2)
    withAttributes:style];
}

static NSData *guide(NSString *name) {
    NSMutableArray *reps = [NSMutableArray array];
    for (int scale = 1; scale <= 2; ++scale) {
        NSBitmapImageRep *bitmap = [[NSBitmapImageRep alloc] initWithBitmapDataPlanes:NULL
            pixelsWide:width * scale pixelsHigh:height * scale bitsPerSample:8 samplesPerPixel:4
            hasAlpha:YES isPlanar:NO colorSpaceName:NSCalibratedRGBColorSpace bytesPerRow:0 bitsPerPixel:0];
        [NSGraphicsContext saveGraphicsState];
        NSGraphicsContext.currentContext = [NSGraphicsContext graphicsContextWithBitmapImageRep:bitmap];
        CGContextScaleCTM(NSGraphicsContext.currentContext.CGContext, scale, scale);
        [color(0xfaf5ec) setFill];
        NSRectFill(NSMakeRect(0, 0, width, height));
        line(@"将左侧应用拖入右侧的「应用程序」", 51, 26, NSFontWeightSemibold, 0x1c2942);
        const CGFloat y = height - centerY;
        NSBezierPath *arrow = [NSBezierPath bezierPath];
        arrow.lineWidth = 9;
        arrow.lineCapStyle = NSLineCapStyleRound;
        arrow.lineJoinStyle = NSLineJoinStyleRound;
        [arrow moveToPoint:NSMakePoint(262, y)];
        [arrow lineToPoint:NSMakePoint(418, y)];
        [arrow moveToPoint:NSMakePoint(389, y + 28)];
        [arrow lineToPoint:NSMakePoint(418, y)];
        [arrow lineToPoint:NSMakePoint(389, y - 28)];
        [color(0x09695f) setStroke];
        [arrow stroke];
        line(@"向右拖动", 210, 17, NSFontWeightMedium, 0x085950);
        [color(0x18283f) setFill];
        NSRectFill(NSMakeRect(0, 0, width, 118));
        [color(0xdbbb85) setFill];
        NSRectFill(NSMakeRect(0, 116, width, 2));
        line(@"复制进度消失后，双击右侧文件夹", 329, 21, NSFontWeightSemibold, 0xffe2ae);
        line([NSString stringWithFormat:@"找到并打开 %@，即可登录。", name],
             368, 18, NSFontWeightMedium, 0xfffaf0);
        [NSGraphicsContext restoreGraphicsState];
        bitmap.size = NSMakeSize(width, height);
        [reps addObject:bitmap];
    }
    return [NSBitmapImageRep TIFFRepresentationOfImageRepsInArray:reps
                                               usingCompression:NSTIFFCompressionLZW factor:0];
}

static void integer(NSMutableData *out, uint32_t value) {
    uint32_t be = htonl(value);
    [out appendBytes:&be length:4];
}

static void record(NSMutableData *out, NSString *name, const char *tag, NSData *blob) {
    integer(out, (uint32_t)name.length);
    [out appendData:[name dataUsingEncoding:NSUTF16BigEndianStringEncoding]];
    [out appendBytes:tag length:8];
    if (blob) {
        integer(out, (uint32_t)blob.length);
        [out appendData:blob];
    }
}

static NSData *plist(NSDictionary *values) {
    return [NSPropertyListSerialization dataWithPropertyList:values
        format:NSPropertyListBinaryFormat_v1_0 options:0 error:NULL];
}

static NSData *location(int x) {
    uint32_t data[] = {htonl(x), htonl(centerY), UINT32_MAX, htonl(0xffff0000)};
    return [NSData dataWithBytes:data length:sizeof(data)];
}

// A fixed single-leaf Finder store for this volume. Format reference:
// https://metacpan.org/dist/Mac-Finder-DSStore/view/DSStoreFormat.pod
static NSData *layout(NSString *app, NSData *alias) {
    NSMutableData *out = [NSMutableData data];
    integer(out, 1);
    [out appendBytes:"Bud1" length:4];
    integer(out, 2048); integer(out, 2048); integer(out, 2048);
    // Offsets are relative to byte four. DSDB header at 32, allocator
    // at 2048 and the only 4 KiB leaf at 4096.
    out.length = 4 + 32;
    integer(out, 2); integer(out, 0); integer(out, 6); integer(out, 1); integer(out, 4096);
    out.length = 4 + 2048;
    integer(out, 3); integer(out, 0);
    integer(out, 2048 | 11); integer(out, 32 | 5); integer(out, 4096 | 12);
    out.length += (256 - 3) * 4;
    integer(out, 1);
    [out appendBytes:"\004DSDB" length:5];
    integer(out, 1);
    for (int n = 0; n < 32; ++n) {
        BOOL freeBlock = (6 <= n && n <= 10) || (13 <= n && n < 31);
        integer(out, freeBlock);
        if (freeBlock) integer(out, 1u << n);
    }
    out.length = 4 + 4096;
    integer(out, 0); integer(out, 6);
    record(out, @".", "bwspblob", plist(@{
        @"WindowBounds":[NSString stringWithFormat:@"{{180, 145}, {%d, %d}}", width, height + titleBar],
        @"ShowToolbar":@NO, @"ShowSidebar":@NO, @"ShowStatusBar":@NO, @"ShowPathbar":@NO,
        @"ShowTabView":@NO, @"ShowPreviewPane":@NO, @"ContainerShowSidebar":@NO}));
    record(out, @".", "icvpblob", plist(@{
        // Finder needs a complete color even when the background is an image.
        // Without it Finder falls back to its default icons and white canvas.
        @"backgroundColorRed":@1.0, @"backgroundColorGreen":@1.0, @"backgroundColorBlue":@1.0,
        @"backgroundType":@2, @"backgroundImageAlias":alias, @"arrangeBy":@"none",
        @"iconSize":@108.0, @"textSize":@14.0, @"gridSpacing":@100.0, @"labelOnBottom":@YES,
        @"showIconPreview":@YES, @"showItemInfo":@NO, @"viewOptionsVersion":@1,
        @"gridOffsetX":@0.0, @"gridOffsetY":@0.0, @"scrollPositionX":@0.0, @"scrollPositionY":@0.0}));
    record(out, @".", "vSrnlong", nil); integer(out, 1);
    record(out, @".", "vstltype", nil); [out appendBytes:"icnv" length:4];
    record(out, @"Applications", "Ilocblob", location(right));
    record(out, app, "Ilocblob", location(left));
    if (out.length > 4 + 8192) abort();
    out.length = 4 + 8192;
    return out;
}

// Keep the alias for the file on this volume. The system also includes an
// optional alias (tag 20) for the writable source DMG on the build Mac, which
// would leak the builder's local path and point Finder at a temporary file.
static NSData *volumeAlias(NSData *source) {
    const uint8_t *bytes = source.bytes;
    if (source.length < 154 || OSReadBigInt16(bytes, 6) != 2 ||
        OSReadBigInt16(bytes, 4) != source.length) return nil;
    NSMutableData *copy = [[source subdataWithRange:NSMakeRange(0, 150)] mutableCopy];
    for (NSUInteger offset = 150; offset + 4 <= source.length;) {
        uint16_t tag = OSReadBigInt16(bytes, offset);
        NSUInteger count = OSReadBigInt16(bytes, offset + 2);
        NSUInteger size = 4 + count + (count & 1);
        if (offset + size > source.length) return nil;
        if (tag != 20) [copy appendBytes:bytes + offset length:size];
        offset += size;
        if (tag == 0xffff && !count && offset == source.length) {
            OSWriteBigInt16(copy.mutableBytes, 4, (uint16_t)copy.length);
            return copy;
        }
    }
    return nil;
}

int main(int argc, char **argv) {
    @autoreleasepool {
        if (argc != 3) return 1;
        NSString *name = @(argv[2]);
        NSString *app = [name stringByAppendingString:@".app"];
        NSURL *volume = [NSURL fileURLWithPath:@(argv[1]) isDirectory:YES];
        NSURL *folder = [volume URLByAppendingPathComponent:@".background" isDirectory:YES];
        NSURL *image = [folder URLByAppendingPathComponent:@"install.tiff"];
        if (![NSFileManager.defaultManager createDirectoryAtURL:folder withIntermediateDirectories:NO
              attributes:nil error:NULL] || ![guide(name) writeToURL:image options:NSDataWritingWithoutOverwriting error:NULL])
            return 2;
        // Finder's icon view uses a classic alias, created on the actual HFS+ volume.
        AliasHandle handle = NULL;
        if (FSNewAliasFromPath(NULL, image.fileSystemRepresentation, 0, &handle, NULL) != noErr || !handle)
            return 3;
        NSData *alias = [NSData dataWithBytes:*handle length:GetAliasSize(handle)];
        DisposeHandle((Handle)handle);
        alias = volumeAlias(alias);
        if (!alias) return 5;
        NSURL *store = [volume URLByAppendingPathComponent:@".DS_Store"];
        return [layout(app, alias) writeToURL:store options:NSDataWritingWithoutOverwriting error:NULL] ? 0 : 4;
    }
}
