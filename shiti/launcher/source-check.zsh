#!/bin/zsh
set -euo pipefail
umask 077
cd "${0:A:h}/../.."
target="$PWD/output/desktop/拾题验收.app"
[[ -d "$target" ]] || zsh shiti/launcher/build.zsh --qa
mkdir -p output/desktop-check
export SHITI_QA_DIR=$(mktemp -d "$PWD/output/desktop-check/原版.XXXXXX")
export SHITI_HOME="$SHITI_QA_DIR/资料"
export SHITI_QA_SCRIPT="$SHITI_QA_DIR/driver.js"
if [[ "${SHITI_QA_OUTPUT:-}" == images ]]; then
  export SHITI_QA_PDF="$SHITI_QA_DIR/图片原题练习卷.pdf"
elif [[ "${SHITI_QA_OUTPUT:-}" == quiz ]]; then
  # Print.m captures both QA branches before either system panel.
  export SHITI_QA_PDF="$SHITI_QA_DIR/组卷导出.pdf"
  export SHITI_QA_PRINT_PDF="$SHITI_QA_DIR/组卷打印.pdf"
fi
unset DEEPSEEK_API_KEY
print "$SHITI_QA_DIR"
"$target/Contents/Resources/runtime/bin/python3" -s -E -B shiti/launcher/teacher-fixture.py
python3 - <<'PY'
from pathlib import Path
import os,base64,json
work=Path(os.environ['SHITI_QA_DIR'])
test={'1':'output-test.js','mixed':'mixed-test.js','quiz':'quiz-compare-test.js','images':'image-test.js','prefer':'prefer-test.js','auto':'auto-test.js','finish':'finish-test.js'}.get(os.getenv('SHITI_QA_OUTPUT'),'source-test.js')
code=(Path('shiti/launcher')/test).read_text()
if test=='image-test.js':
 images=[(p.name,base64.b64encode(p.read_bytes()).decode()) for p in sorted(work.glob('原题*.*'))]
 assert len(images)==4
 code=code.replace('__IMAGE_FIXTURES__',json.dumps(images))
for placeholder,name in [('__SPREAD__','对折.pdf'),('__A4__','原版.pdf')]:
 if placeholder in code:
  code=code.replace(placeholder,base64.b64encode((work/name).read_bytes()).decode())
Path(os.environ['SHITI_QA_SCRIPT']).write_text(code)
PY
"$target/Contents/MacOS/Shiti"
if [[ "${SHITI_QA_OUTPUT:-}" == images ]]; then
  [[ -s "$SHITI_QA_PDF" ]]
elif [[ "${SHITI_QA_OUTPUT:-}" == quiz ]]; then
  [[ -s "$SHITI_QA_PDF" && -s "$SHITI_QA_PRINT_PDF" ]]
  # PDF metadata may differ. Compare the rendered A4 pages from both native paths.
  /usr/bin/swift - "$SHITI_QA_PDF" "$SHITI_QA_PRINT_PDF" <<'SWIFT'
import Foundation
import CoreGraphics
func fail(_ message: String) -> Never { print(message); exit(1) }
func pages(_ path: String) -> CGPDFDocument {
    guard let document = CGPDFDocument(URL(fileURLWithPath: path) as CFURL),
          document.numberOfPages > 1 else { fail("验收未生成多页 PDF") }
    return document
}
func rendered(_ document: CGPDFDocument, _ index: Int) -> Data {
    guard let page = document.page(at: index),
          let context = CGContext(data: nil, width: 1191, height: 1684, bitsPerComponent: 8,
                                  bytesPerRow: 1191 * 4, space: CGColorSpaceCreateDeviceRGB(),
                                  bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)
    else { fail("无法读取验收 PDF 第 \(index) 页") }
    let box = page.getBoxRect(.mediaBox)
    guard abs(box.width - 595.28) < 1 && abs(box.height - 841.89) < 1 else { fail("验收 PDF 纸张尺寸有误") }
    context.scaleBy(x: 2, y: 2)
    context.drawPDFPage(page)
    return Data(bytes: context.data!, count: context.bytesPerRow * context.height)
}
let pdf = pages(CommandLine.arguments[1]), printJob = pages(CommandLine.arguments[2])
guard pdf.numberOfPages == printJob.numberOfPages else { fail("导出和打印页数不同") }
for i in 1...pdf.numberOfPages {
    if rendered(pdf, i) != rendered(printJob, i) { fail("导出和打印第 \(i) 页不同") }
}
print("组卷导出和打印的 \(pdf.numberOfPages) 页内容一致")
SWIFT
  # Use the linked, disposable worksheet from the comparison test. Restart
  # to check that the saved review can be found and undone in a new session.
  export SHITI_QA_SCRIPT="$PWD/shiti/launcher/quiz-review-test.js"
  "$target/Contents/MacOS/Shiti"
  "$target/Contents/MacOS/Shiti"
fi
