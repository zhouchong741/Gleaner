#!/bin/zsh
# A disposable offline end-to-end fixture, no scanner or network required.
set -euo pipefail
umask 077
cd "${0:A:h}/../.."
target="$PWD/output/desktop/拾题验收.app"
[[ -d "$target" ]] || zsh shiti/launcher/build.zsh --qa
mkdir -p output/desktop-check
export SHITI_QA_DIR=$(mktemp -d "$PWD/output/desktop-check/整卷.XXXXXX")
export SHITI_HOME="$SHITI_QA_DIR/资料"
export SHITI_QA_ORIGINAL_PDF="$SHITI_QA_DIR/整卷.pdf"
export SHITI_QA_SCRIPT="$PWD/shiti/launcher/exam-test.js"
unset DEEPSEEK_API_KEY
print "$SHITI_QA_DIR"
"$target/Contents/Resources/runtime/bin/python3" -s -E -B - <<'PY'
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
import sys,hashlib,shutil
sys.path.insert(0,'shiti')
import engine as e
group=None
for i in range(1,5):
    root=e.allocate('数学单元练习（合成样例）','数学','A4',group=group)
    if group is None:group=root.name
    page=Image.new('RGB',(720,960),'white')
    draw=ImageDraw.Draw(page)
    font=ImageFont.truetype('/System/Library/Fonts/Helvetica.ttc',26)
    draw.text((55,36),f'MATH    /    0{i}',font=font,fill='#454952')
    draw.line([(55,80),(665,80)],fill='#aaaaaa',width=1)
    for q in range(6):
        y=q*132+145
        draw.text((59,y),f'{q+1}.    {i*10+q} + 15 = (       )',font=font,fill='#333333')
        draw.line([(310,y+27),(327,y+39),(362,y-5)] if q else [(293,y+2),(334,y+38)],fill='#eb5363',width=3)
        if not q:draw.line([(293,y+38),(334,y+2)],fill='#eb5363',width=3)
    page.save(root/'body.png')
    shutil.copyfile(root/'body.png',root/'original.png')
    page.save(root/'preview.jpg')
    page.save(root/'original.jpg')
    sha=hashlib.sha256((root/'body.png').read_bytes()).hexdigest()
    e.write(root/'body-ocr.json',dict(bounds=[0,0,720,960],sha256=sha,rows=[]))
    e.set_meta(root,stage='prepared',body=sha,source='导入图片',ocr=6,angle=0,shape=[720,960])
    out=root/'deepseek'
    out.mkdir()
    e.write(out/'prediction.json',dict(run={'provider':'deepseek','model':'offline','sha256':sha,'elapsed':0,'usage':{}},questions=[
        dict(id='1',left=43,top=107,right=673,bottom=228,kind='text',lines=[f'{10*i} + 15 = （　　　）'],
             instruction='计算。',tables=[],mark='wrong',doubt='',topic='两位数加法',answer=str(10*i+15),explain='加法练习。')]))
PY
"$target/Contents/MacOS/Shiti"
[[ -s "$SHITI_QA_ORIGINAL_PDF" ]]
