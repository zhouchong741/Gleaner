set -euo pipefail
# Offline QA for interrupted scans and read-only recovery after a damaged index.
umask 077
cd "${0:A:h}/../.."
unset DEEPSEEK_API_KEY
mkdir -p output/desktop-check
Q="$PWD/output/desktop-check"
export SHITI_QA_SCRIPT="$PWD/shiti/launcher/recovery-test.js"
export SHITI_QA_DIR=$(mktemp -d "$Q/scan.XXXXX")
export SHITI_HOME="$SHITI_QA_DIR/isolated"
T="$PWD/output/desktop/拾题验收.app"
"$T/Contents/Resources/runtime/bin/python3" -s -E -B - <<'PY'
import sys
sys.path.insert(0,'shiti')
import engine,archive_guard
from PIL import Image
from io import BytesIO
sample=BytesIO()
Image.new('RGB',(480,720),'white').save(sample,'PNG')
first=engine.allocate()
engine.acquire(first,sample.getvalue())
second=engine.allocate(group=first.name)
(second/'originals'/'draft.png').write_bytes(sample.getvalue())
engine.write(engine.HOME/'archive.json',dict(rev=1,data=dict(pages={},notes={},corrections={})))
PY
"$T/Contents/MacOS/Shiti"
printf '{' > "$SHITI_HOME/archive.json"
"$T/Contents/MacOS/Shiti"
[[ $(cat "$SHITI_HOME/archive.json") == '{' ]]
