#!/bin/zsh
# QA uses its own bundle identifier, library, backend and output. Do not run against user data.
set -euo pipefail
umask 077
cd "${0:A:h}"
root="${PWD:h:h}"
report="$root/output/desktop-check"
mkdir -p "$report"
work=$(mktemp -d "$report/运行.XXXXXX")
app="$root/output/desktop/拾题验收.app"
support="$work/本机资料"
mkdir -p "$support"
copied_pages=()
if [[ -n "${SHITI_CHECK_FIXTURE:-}" ]]; then
  cp -p "$SHITI_CHECK_FIXTURE/archive.json" "$support/"
  mkdir -p "$support/papers"
  for record in "$SHITI_CHECK_FIXTURE"/papers/*(N/); do
    [[ -f "$record/deepseek/AI实卷校对.html" ]] || continue
    page="$support/papers/${record:t}"
    mkdir -p "$page/deepseek"
    cp "$record"/{page.json,preview.jpg,body.png,body-ocr.json} "$page/"
    cp "$record/deepseek"/{AI实卷校对.html,review.json} "$page/deepseek/"
    if [[ -e "$record/aligned.png" ]]; then cp "$record/aligned.png" "$page/"; fi
    copied_pages+=("$page")
  done
fi
# Only the opt-in test target contains the driver.
[[ -d "$app" ]] || zsh build.zsh --qa
export SHITI_QA_DIR="$work"
export SHITI_HOME="$support"
export SHITI_QA_PDF="$work/错题练习.pdf"
export SHITI_QA_SCRIPT="${SHITI_QA_SCRIPT:-$PWD/window-test.js}"
if [[ "${1:-}" == --settings ]]; then
  [[ -n "${SHITI_CHECK_FIXTURE:-}" ]] || { print -u2 '请指定用于复制的校对样例。'; exit 1; }
  export SHITI_QA_SCRIPT="$PWD/settings-test.js"
  export SHITI_QA_KEYS=1
elif [[ "${1:-}" == --pickers ]]; then
  [[ -n "${SHITI_CHECK_FIXTURE:-}" ]] || { print -u2 '请指定用于复制的校对样例。'; exit 1; }
  export SHITI_QA_SCRIPT="$PWD/picker-test.js"
fi
unset DEEPSEEK_API_KEY
print "$work"
"$app/Contents/MacOS/Shiti"
if [[ "${1:-}" == --settings ]]; then
  # Logical deletion leaves every original scan in its existing page directory.
  [[ ! -e "$support/废纸篓" && ! -e "$support/.pending-delete.json" ]]
  for page in "${copied_pages[@]}"; do
    [[ -s "$page/page.json" && -s "$page/preview.jpg" && -s "$page/body.png" &&
       -s "$page/deepseek/review.json" && -s "$page/deepseek/AI实卷校对.html" ]]
  done
elif [[ "${1:-}" == --pickers ]]; then
  [[ -s "$work/days.png" && -s "$work/pdf.png" ]]
elif [[ -n "${SHITI_CHECK_FIXTURE:-}" ]]; then
  [[ -s "$SHITI_QA_PDF" ]]
fi
for cycle in {1..50}; do
   if [[ ! -f "$support/session.json" ]]; then print '独立窗口保存并退出成功'; exit 0; fi
   sleep .1
done
exit 1
