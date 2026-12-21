#!/bin/zsh
# Assemble from a whitelist. The signed app never embeds user papers or keys.
set -euo pipefail
umask 077
cd "${0:A:h}"
root="${PWD:h:h}"
output="$root/output/desktop"
mkdir -p "$output"
appname=拾题.app
typeset -a extra
extra=()
if (( $# == 0 )); then
  # Never auto-provision or fall back. A new identity means another Keychain prompt.
  signing_id=$(/usr/bin/python3 -I -B signing.py)
  [[ ${#signing_id} == 40 && "$signing_id" != *[^0-9A-F]* ]]
elif (( $# == 1 )) && [[ "$1" == --qa ]]; then
  appname=拾题验收.app
  extra+=(-DSHITI_QA=1)
else
  print -u2 '用法：build.zsh [--qa]'
  exit 2
fi
work=$(mktemp -d "$output/.stage.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
app="$work/$appname"
contents="$app/Contents"
pkg="$contents/Resources/Paper"
mkdir -p "$contents/MacOS" "$pkg"/{demo,shiti,ai,bin} "$work/Logo.iconset"
cp Info.plist "$contents/Info.plist"
if [[ "$appname" == "拾题验收.app" ]]; then
  plutil -replace CFBundleIdentifier -string local.paper.shiti.check "$contents/Info.plist"
  plutil -replace CFBundleDisplayName -string 拾题验收 "$contents/Info.plist"
fi
plutil -lint "$contents/Info.plist"
clang -O2 -fobjc-arc -framework AppKit icon.m -o "$work/icon"
"$work/icon" "$work/Logo.iconset"
iconutil -c icns -o "$contents/Resources/Shiti.icns" "$work/Logo.iconset"
cp "$root/index.html" "$pkg/"
cp "$root/demo"/{bridge.py,design.css,hero.svg,picker.js,print.js,print.css,scrollbars.css,scrollbars.js} "$pkg/demo/"
cp "$root/ai"/{analyze,cloud,deepseek,editor,ink,layout,operators,prepare,rebuild}.py "$pkg/ai/"
cp "$root/shiti"/{ai_tasks,archive_guard,scan_recovery,backup,backup_compact,backup_repo,batch,bands,editor_live,engine,marks,pairing,page_health,page_tx,paper_history,print_fonts,print_geometry,print_layout,recognize,registration,server,source_ai,teacher,teacher_batch,trash}.py "$pkg/shiti/"
cp "$root/shiti"/{study.js,app.js,backup.js,recovery.js,exam.js,live.js,sources.js,compare.js,desktop.js,print-native.js,original-print.js,source-review.js,practice.js,mix.js,quiz-review.js,print-check.js,quiz-list.js,quiz-view.js,ai-print.js,typeset.js,more.js,live.css,exam.css,sources.css,compare.css,practice.css,mix.css,quiz-view.css,quiz-list.css,more.css,shell.html} "$pkg/shiti/"
clang -O2 -fobjc-arc -mmacosx-version-min=14.0 -framework Foundation -framework ImageCaptureCore \
   "$root/shiti/capture.m" -o "$pkg/bin/capture"
swiftc -O -target "$(uname -m)-apple-macosx14.0" "$root/ai/vision.swift" -o "$pkg/bin/vision"
swiftc -O -target "$(uname -m)-apple-macosx14.0" "$root/shiti/OriginalImages.swift" -o "$pkg/bin/original-images"
clang -O2 -fobjc-arc -Wall -Wextra -Wno-unused-parameter -mmacosx-version-min=14.0 \
   "${extra[@]}" -framework AppKit -framework WebKit -framework UniformTypeIdentifiers -framework PDFKit \
   -framework ImageCaptureCore -framework Security -framework CoreGraphics -framework ImageIO main.m Print.m Keys.m PaperPDF.m Storage.m -o "$contents/MacOS/Shiti"
# These local workers never read the keychain. Keep them identical in QA and release.
for program in capture vision original-images; do
  codesign --force --sign - --timestamp=none "$pkg/bin/$program"
done
if [[ -n "${SHITI_RUNTIME_CACHE:-}" && -x "$SHITI_RUNTIME_CACHE/bin/python3" ]]; then
  ditto "$SHITI_RUNTIME_CACHE" "$contents/Resources/runtime"
else
  zsh runtime.zsh "$contents"
fi
if [[ "$appname" == "拾题验收.app" ]]; then
  /usr/bin/codesign --force --sign - --timestamp=none "$app"
else
  [[ "$(/usr/bin/plutil -extract CFBundleIdentifier raw "$contents/Info.plist")" == local.paper.shiti ]]
  requirement="identifier \"local.paper.shiti\" and certificate leaf = H\"$signing_id\""
  /usr/bin/codesign --force --sign "$signing_id" --keychain "$HOME/Library/Keychains/login.keychain-db" \
     --timestamp=none -r="designated => $requirement" "$app"
  /usr/bin/codesign --verify -R="$requirement" "$app"
fi
/usr/bin/codesign --verify --deep --strict "$app"
prev="$output/$appname"
if [[ -e "$prev" ]]; then
  [[ -f "$prev/Contents/MacOS/Shiti" && ! -L "$prev" ]] || exit 1
  mv "$prev" "$work/previous.app"
fi
mv "$app" "$prev" || { [[ ! -e "$work/previous.app" ]] || mv "$work/previous.app" "$prev"; exit 1; }
print "$prev"
