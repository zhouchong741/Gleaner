// Local page OCR. Build with swiftc ai/vision.swift -o vision.
// Output boxes are in the input image's pixel coordinates, measured from the top left.
import Foundation
import ImageIO
import Vision

func fail(_ reason: String) -> Never {
    FileHandle.standardError.write(Data((reason + "\n").utf8))
    exit(1)
}

guard CommandLine.arguments.count == 2 else { fail("Usage: vision input.png >ocr.json") }
let url = URL(fileURLWithPath: CommandLine.arguments[1])
guard let source = CGImageSourceCreateWithURL(url as CFURL, nil),
      let image = CGImageSourceCreateImageAtIndex(source, 0, nil) else {
    fail("Cannot decode the first page of this image.")
}
let width = image.width, height = image.height
func pixels(_ r: CGRect, text: String) -> [String:Any] {
    let box = VNImageRectForNormalizedRect(r, width, height).integral.intersection(
        CGRect(x: 0, y: 0, width: width, height: height))
    guard !box.isNull else { return ["text": text] }
    return ["text": text, "x": Int(box.minX), "y": height - Int(box.maxY),
            "w": Int(box.width), "h": Int(box.height)]
}

let request = VNRecognizeTextRequest()
request.recognitionLevel = .accurate
request.recognitionLanguages = ["zh-Hans", "en-US"]
request.usesLanguageCorrection = false
request.minimumTextHeight = 0.006
let handler = VNImageRequestHandler(cgImage: image, orientation: .up, options: [:])
do {
    try handler.perform([request])
    var lines = [[String:Any]]()
    for observation in request.results ?? [] {
        guard let candidate = observation.topCandidates(1).first else { continue }
        let text = candidate.string
        var line = pixels(observation.boundingBox, text: text)
        guard line["x"] != nil else { continue }
        line["confidence"] = candidate.confidence
        // Vision estimates subranges; adjacent characters can share a word box.
        var chars = [[String:Any]]()
        for start in text.indices {
            let range = start..<text.index(after: start)
            if let region = try? candidate.boundingBox(for: range) {
                let char = pixels(region.boundingBox, text: String(text[range]))
                if char["x"] != nil { chars.append(char) }
            }
        }
        line["chars"] = chars
        lines.append(line)
    }
    let data = try JSONSerialization.data(withJSONObject: lines, options: [.sortedKeys])
    FileHandle.standardOutput.write(data)
    FileHandle.standardOutput.write(Data([10]))
} catch { fail("Vision failed: \(error.localizedDescription)") }
