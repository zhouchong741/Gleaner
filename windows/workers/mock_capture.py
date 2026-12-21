"""Isolated QA scanner. Never reads real scans or calls any device API."""
import hashlib
import json
import os
from pathlib import Path
import sys
import time

from PIL import Image, ImageDraw, ImageFont

SCENARIOS = ('normal','empty','usb','network','busy','offline','timeout','interrupted','damaged','no-progress')


def scenario():
    control = os.environ.get('SHITI_MOCK_STATE')
    value = Path(control).read_text(encoding='utf-8-sig').strip() if control and Path(control).is_file() else 'normal'
    return value if value in SCENARIOS else 'empty'


def devices():
    state = scenario()
    return [dict(id=hashlib.sha256(('qa:' + link).encode()).hexdigest(),
                 transport=link, name='EPSON L4260 Series · 模拟')
            for link in ('usb','network') if state not in ('empty','offline') and
            (state not in ('usb','network') or state == link)]


def fixture(dest, number):
    image = Image.new('RGB', (1700,2340), 'white')
    pen = ImageDraw.Draw(image)
    try:
        font = ImageFont.truetype('arial.ttf', 57)
    except OSError:
        font = ImageFont.load_default(size=57)
    pen.text((110,110), f'Math   /   Sheet {number}      Name: _______', fill='black', font=font)
    for n in range(1,8):
        y = 250*n + 96
        pen.text((130,y), f'{n}.   {number*10+n} + {n+4} = ______', fill='black', font=font)
        if n % 2:
            pen.line((1040,y,1130,y+80), fill='#df2020',width=10)
            pen.line((1040,y+80,1130,y), fill='#df2020',width=10)
    image.save(dest, format='TIFF', dpi=(200,200), compression='tiff_lzw')


def sample_response(root):
    '''Seed only our synthetic math scan. The app replays it through normal local recovery.'''
    page = json.loads((root/'page.json').read_bytes())
    if (page['subject']!='数学' or page['source']!='EPSON L4260 Series · 模拟'
            or page['stage']!='prepared' or not (root/'originals/scan.tiff').is_file()):
        return
    info = json.loads((root/'body-ocr.json').read_bytes())
    left,top,right,bottom = info['bounds']
    def coord(value, start, end):
        return max(0,min(1000,round((value-start)*1000/(end-start))))
    questions = []
    for n in range(1,8):
        y = 250*n + 96
        if y+35<top or y+35>=bottom:
            continue
        a,b = 10*page['part']+n, n+4
        questions.append(dict(id=str(n),left=coord(95,left,right),right=coord(1230,left,right),
            top=coord(y-16,top,bottom),bottom=coord(y+115,top,bottom),kind='text',
            lines=[f'{a} + {b} = ______'],instruction='计算下列各题。',tables=[],
            mark='wrong' if n%2 else 'none',doubt='',topic='整数加法',answer=str(a+b),
            explain=f'把 {a} 和 {b} 相加，得到 {a+b}。'))
    if not questions:
        return
    # Same wire format as an interrupted recognition, with zero billable tokens.
    run = dict(provider='deepseek',model='离线模拟样题',subject='数学',sha256=info['sha256'],
               elapsed=0,usage={'total_tokens':0},mock=True)
    folder = root/'deepseek'
    folder.mkdir(mode=0o700,exist_ok=True)
    with (folder/'response.json').open('x',encoding='utf8') as stream:
        json.dump(dict(run=run,questions=questions),stream)


def main(args):
    if args==['--fixture']:
        sample_response(Path.cwd())
        return 0
    if args[0] == '--list':
        print(json.dumps(devices()))
        return 0
    d = next((x for x in devices() if x['id']==args[1]), None)
    if not d:
        return 1
    time.sleep(.18)
    if scenario() == 'busy':
        return 8
    settings = json.dumps(dict(d, dpi=200, depth=8))
    if args[0] == '--check':
        print(settings)
        return 0
    if args[0] != '--scan':
        return 64
    for msg in ['found','open','initializing','settings:'+settings,'started']:
        print('scan:'+msg, flush=True)
    dest = Path('originals/scan.tiff')
    for pct in range(10,101,10):
        time.sleep(.14)
        if d not in devices():
            return 1
        if scenario() != 'no-progress':
            print('scan:'+str(pct), flush=True)
        if pct == 50 and scenario() == 'timeout':
            return 4
    if scenario() == 'damaged':
        dest.write_bytes(b'truncated fixture')
    else:
        page = json.loads(Path('page.json').read_bytes())
        fixture(dest, int(page['part']))
    print('scan:received', flush=True)
    return 5 if scenario() == 'interrupted' else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
