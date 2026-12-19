// Run in a separate process with private, extensionless inputs in page order.
import CoreGraphics
import Foundation
import ImageIO
import UniformTypeIdentifiers

private let limit = 100 * 1024 * 1024
private let types = [UTType.png, .jpeg, .webP, .tiff, .heic, .heif].map(\.identifier)

private struct Failure: Error {
    let message: String
    init(_ message: String) { self.message = message }
}

// ImageIO will sometimes decode a truncated file with blank pixels at the end.
private func checkEnd(_ bytes: Data, type: String) throws {
    if type == UTType.jpeg.identifier {
        guard let scan = bytes.range(of: Data([0xff, 0xda]), options: .backwards),
              bytes.range(of: Data([0xff, 0xd9]), in: scan.upperBound..<bytes.endIndex) != nil
        else { throw Failure("JPEG 文件不完整，请重新导出。") }
    } else if type == UTType.png.identifier {
        guard bytes.range(of: Data([73, 69, 78, 68, 174, 66, 96, 130]), options: .backwards) != nil
        else { throw Failure("PNG 文件不完整，请重新导出。") }
    }
}

private func pageImage(_ url: URL, remaining: inout Int) throws -> CGImage {
    let properties = try url.resourceValues(forKeys: [.isRegularFileKey, .fileSizeKey])
    guard properties.isRegularFile == true, let size = properties.fileSize, size > 0
    else { throw Failure("文件为空或不可读取。") }
    guard size <= remaining else { throw Failure("图片总大小不能超过 100 MB。") }
    remaining -= size
    let bytes = try Data(contentsOf: url, options: .mappedIfSafe)
    guard let source = CGImageSourceCreateWithData(bytes as CFData, [kCGImageSourceShouldCache: false] as CFDictionary),
          let type = CGImageSourceGetType(source) as String?, types.contains(type)
    else { throw Failure("请选择 JPG、PNG、HEIC、HEIF、WebP 或 TIFF 图片。") }
    // ImageIO also advertises AVIF as public.heif when the AVIF codec is filtered out.
    if type == UTType.heif.identifier, bytes.count >= 12,
       ["avif", "avis"].contains(String(decoding: bytes[8..<12], as: UTF8.self)) {
        throw Failure("请将 AVIF 图片另存为 PNG 或 JPG。")
    }
    try checkEnd(bytes, type: type)
    let count = CGImageSourceGetCount(source)
    guard count <= 1 else { throw Failure("包含多帧或多页，请先另存为单张图片。") }
    guard count == 1, CGImageSourceGetStatus(source) == .statusComplete,
          let info = CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [CFString: Any],
          let w = info[kCGImagePropertyPixelWidth] as? Int,
          let h = info[kCGImagePropertyPixelHeight] as? Int
    else { throw Failure("图片损坏或不完整，请重新导出。") }
    guard (16...16384).contains(w), (16...16384).contains(h), w * h <= 64_000_000,
          max(w, h) < 12 * min(w, h)
    else { throw Failure("图片尺寸或比例异常，请裁切或缩小后再试。") }

    // Preserve extra width for a landscape two-page spread. ImageIO applies
    // EXIF orientation, including mirroring, before the pairing UI sees it.
    let swapsAxes = (5...8).contains(info[kCGImagePropertyOrientation] as? Int ?? 1)
    let (width, height) = swapsAxes ? (h, w) : (w, h)
    let edge = width > height ? min(6500, 4096 * width / height) : 4096
    let options: [CFString: Any] = [
        kCGImageSourceCreateThumbnailFromImageAlways: true,
        kCGImageSourceCreateThumbnailWithTransform: true,
        kCGImageSourceThumbnailMaxPixelSize: min(edge, max(w, h)),
        kCGImageSourceShouldCacheImmediately: true
    ]
    guard let image = CGImageSourceCreateThumbnailAtIndex(source, 0, options as CFDictionary),
          CGImageSourceGetStatusAtIndex(source, 0) == .statusComplete,
          max(image.width, image.height) <= edge, min(image.width, image.height) >= 16
    else { throw Failure("无法解码图片，请重新导出。") }
    // Keep line art lossless. For photos, embed a high-quality JPEG so a
    // handful of noisy camera frames doesn't become a giant RGB PDF.
    if type == UTType.png.identifier || type == UTType.tiff.identifier { return image }
    let data = NSMutableData()
    guard let destination = CGImageDestinationCreateWithData(data, UTType.jpeg.identifier as CFString, 1, nil)
    else { throw Failure("无法准备图片。") }
    let settings: [CFString: Any] = [
        kCGImageDestinationLossyCompressionQuality: 0.94,
        kCGImageDestinationBackgroundColor: CGColor(gray: 1, alpha: 1)
    ]
    CGImageDestinationAddImage(destination, image, settings as CFDictionary)
    guard CGImageDestinationFinalize(destination), let provider = CGDataProvider(data: data),
          let photo = CGImage(jpegDataProviderSource: provider, decode: nil, shouldInterpolate: false, intent: .defaultIntent)
    else { throw Failure("图片损坏或无法转换，请重新导出。") }
    return photo
}

private func convert(to output: URL, inputs: [String]) throws {
    guard (1...200).contains(inputs.count) else { throw Failure("请一次选择 1 到 200 张图片。") }
    if #available(macOS 14.2, *) { CGImageSourceSetAllowableTypes(types as CFArray) }
    let temp = output.deletingLastPathComponent().appendingPathComponent(UUID().uuidString)
    defer { try? FileManager.default.removeItem(at: temp) }
    guard let pdf = CGContext(temp as CFURL, mediaBox: nil, nil) else { throw Failure("无法创建原卷。") }
    func checkSize() throws {
        // URL.resourceValues caches the size even as the PDF grows.
        let attributes = try FileManager.default.attributesOfItem(atPath: temp.path)
        guard let size = attributes[.size] as? NSNumber, size.intValue <= limit
        else { throw Failure("生成的原卷超过 100 MB，请减少图片或降低分辨率。") }
    }
    var remaining = limit
    for (index, path) in inputs.enumerated() {
        do {
            try autoreleasepool {
                let image = try pageImage(URL(fileURLWithPath: path), remaining: &remaining)
                // PDFium rounds media-box coordinates to Float and rounds pixels *up*.
                // A subpixel inset avoids adding a blurry extra column or row at 300 dpi.
                func points(_ px: Int) -> CGFloat { CGFloat(px) * 72 / 300 - 0.001 }
                var box = CGRect(x: 0, y: 0, width: points(image.width), height: points(image.height))
                pdf.beginPage(mediaBox: &box)
                pdf.setFillColor(CGColor(gray: 1, alpha: 1))
                pdf.fill(box)
                pdf.draw(image, in: box)
                pdf.endPage()
                pdf.flush()
                try checkSize()
            }
        } catch {
            pdf.closePDF()
            let reason = (error as? Failure)?.message ?? "文件读写失败，请检查文件和可用空间。"
            throw Failure("第 \(index + 1) 张图片无法导入。\(reason)")
        }
    }
    pdf.closePDF()
    try checkSize()
    guard CGPDFDocument(temp as CFURL)?.numberOfPages == inputs.count
    else { throw Failure("未能生成完整原卷，请检查磁盘可用空间。") }
    try FileManager.default.moveItem(at: temp, to: output)
}

do {
    let args = CommandLine.arguments
    guard args.count >= 3 else { throw Failure("请选择原版图片。") }
    try convert(to: URL(fileURLWithPath: args[1]), inputs: Array(args.dropFirst(2)))
} catch {
    let message = (error as? Failure)?.message ?? "保存原卷失败，请检查磁盘可用空间。"
    FileHandle.standardError.write(Data((message + "\n").utf8))
    exit(1)
}
