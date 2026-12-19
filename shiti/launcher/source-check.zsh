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
fi
