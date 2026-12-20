"""Create a disposable four-page answer sheet and two blank teacher PDFs, offline."""
from functools import lru_cache
from pathlib import Path
import hashlib
import os
import shutil
import sys

from PIL import Image, ImageDraw, ImageFont


# Refuse to import engine (which creates its home on import) until the target
# has been checked. Never merge synthetic questions into an existing library.
os.umask(0o077)
qa = Path(os.environ['SHITI_QA_DIR']).resolve(strict=True)
home = Path(os.environ['SHITI_HOME']).resolve()
paths = [qa/'原版.pdf', qa/'对折.pdf']
image_paths = ([qa/'原题1.png', qa/'原题2.jpg', qa/'原题3.png', qa/'原题4.jpg']
               if os.getenv('SHITI_QA_OUTPUT') == 'images' else [])
if (home.parent != qa or (home.exists() and any(home.iterdir()))
        or any(p.exists() or p.is_symlink() for p in paths + image_paths)):
    raise SystemExit('请提供独立的空验收目录及其中的空资料目录。')
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import engine


W, H = 1680, 2376     # 8 pixels per mm, exactly A4 at 203.2 dpi
INK, RULE, RED = '#202d3d', '#9baabd', '#e33849'
SCENES = [
    ('菜园里的数学', '种了', '棵白菜', 36, 52, '小花园', '菊花', '月季', '朵', 24, 39, '#286d62'),
    ('快乐图书角', '读了', '页故事书', 27, 64, '图书角', '绘本', '诗集', '本', 37, 28, '#415c94'),
    ('一起做手工', '折了', '只纸鹤', 18, 45, '手工坊', '风车', '纸船', '个', 32, 19, '#79588d'),
    ('丰收的果园', '摘了', '个苹果', 47, 82, '水果店', '桃子', '梨子', '个', 48, 35, '#94601b'),
]


@lru_cache(maxsize=16)
def font(size):
    return ImageFont.truetype('/System/Library/Fonts/STHeiti Medium.ttc', size, index=1)


def animal(draw, x, y, rabbit):
    if rabbit:
        for dx in (-42, 42):
            draw.ellipse((x+dx-26,y-180,x+dx+26,y-12), 'white', INK, 6)
            draw.ellipse((x+dx-12,y-149,x+dx+12,y-40), '#ffc6bd')
    else:
        for dx in (-100, 100):
            draw.ellipse((x+dx-39,y-42,x+dx+39,y+12), '#ffe8bf', INK, 6)
    draw.ellipse((x-106,y-88,x+106,y+85), 'white' if rabbit else '#fff1dc', INK, 6)
    if not rabbit:
        for dx in (-62, 0, 62):
            h = y-94 if not dx else y-76
            draw.ellipse((x+dx-42,h-42,x+dx+42,h+42), 'white', INK, 5)
    for dx in (-43, 43):
        draw.ellipse((x+dx-7,y-7,x+dx+7,y+15), INK)
    draw.arc((x-19,y+10,x+19,y+43), 5, 175, INK, 5)


def worksheet(i, scene):
    title, verb, what, a, b, place, first, second, unit, m, n, accent = scene
    blank = Image.new('RGB', (W,H), 'white')
    d = ImageDraw.Draw(blank)

    def label(x, y, s, size=60, color=INK, anchor='lm'):
        d.text((x,y), s, font=font(size), fill=color, anchor=anchor)

    label(85, 102, '二年级数学   /   单元练习', 42, accent)
    label(1595, 102, f'第 {i} 页   /   共 4 页', 42, accent, 'rm')
    d.line((85,164,1595,164), accent, 5)
    label(840, 276, title, 82, accent, 'mm')
    q1 = f'1. 小兔比小羊多{verb}多少{what}？'
    q2 = f'2. {place}有{first}和{second}，一共有多少{unit}？'
    label(114, 465, q1, 66)
    label(114, 1375, q2, 66)
    for x, rabbit, count in [(457, False, a), (1223, True, b)]:
        d.rounded_rectangle((x-345,563,x+345,706), 34, '#f4f8fb', INK, 4)
        label(x, 634, f'我{verb} {count} {what}。', 55, INK, 'mm')
        animal(d, x, 919, rabbit)
        label(x, 1064, '小兔' if rabbit else '小羊', 47, accent, 'mm')
    d.rectangle((253,1497,1427,1650), fill='#eff4f8')
    d.rectangle((253,1497,1427,1803), outline=INK, width=5)
    d.line((840,1497,840,1803), INK, 4)
    d.line((253,1650,1427,1650), INK, 4)
    for x, name, count in [(546, first, m), (1134, second, n)]:
        label(x, 1570, name, 60, INK, 'mm')
        label(x, 1724, f'{count} {unit}', 66, INK, 'mm')
    for y in (1201, 2019):
        label(217, y-32, '列式', 48, accent)
        d.line((366,y,1450,y), RULE, 3)
    d.line((85,2199,1595,2199), RULE, 3)
    label(840, 2278, '认真读题，写出算式，检查单位。', 40, accent, 'mm')
    marked = blank.copy()
    pen = ImageDraw.Draw(marked)
    for y, text in [(1201, f'{b}  −  {a}  =  {b-a+2}'), (2019, f'{m}  +  {n}  =  {m+n-10}')]:
        pen.text((475,y-40), text, font=font(80), fill='#868c96', anchor='lm')
        pen.line([(906,y-134),(1052,y-23),(1169,y+39)], RED, 10)
        pen.line([(910,y+52),(1016,y-17),(1150,y-163)], RED, 10)
    questions = []
    for num, top, bottom, lines, topic, answer, explanation in [
        (1, 167, 537, [q1, f'小羊{verb} {a} {what}，小兔{verb} {b} {what}。'],
         '求相差数', f'{b} - {a} = {b-a}（{what[0]}）', '用较大的数量减去较小的数量。'),
        (2, 551, 885, [q2, f'{first} {m} {unit}，{second} {n} {unit}。'],
         '两位数加法', f'{m} + {n} = {m+n}（{unit}）', '求总数，把两种物品的数量相加。'),
    ]:
        questions.append(dict(id=str(num), left=47, top=top, right=953, bottom=bottom,
                              kind='text', lines=lines, instruction='', tables=[], mark='wrong',
                              doubt='', topic=topic, answer=answer, explain=explanation))
    return blank, marked, questions


pages = []
group = None
for part, scene in enumerate(SCENES, 1):
    blank, marked, questions = worksheet(part, scene)
    if os.getenv('SHITI_QA_OUTPUT') == 'quiz' and part == 2:
        questions[0]['doubt'] = '配图信息需要对照原卷。'
    pages.append(blank)
    root = engine.allocate('二年级数学单元练习（合成样例）', '数学', 'A4', group=group)
    if os.getenv('SHITI_QA_OUTPUT') != 'finish':
        group = group or root.name
    marked.save(root/'body.png')
    engine.preview(marked, root/'preview.jpg')
    shutil.copyfile(root/'body.png', root/'original.png')
    shutil.copyfile(root/'preview.jpg', root/'original.jpg')
    sha = hashlib.sha256((root/'body.png').read_bytes()).hexdigest()
    engine.write(root/'body-ocr.json', dict(bounds=[0,0,W,H], sha256=sha, rows=[]))
    engine.set_meta(root, stage='prepared', source='导入图片', body=sha, shape=[W,H],
                    dimensions=[W,H], angle=0, ocr=0, rect=[0,0,1,1])
    (root/'deepseek').mkdir()
    run = dict(provider='deepseek', model='offline', sha256=sha, elapsed=0, usage={})
    engine.write(root/'deepseek/prediction.json', dict(run=run, questions=questions))
    result = engine.identify(root.name, sha, key_provider=lambda: '')
    assert result['selected'] == 2

spreads = []
for left, right in zip(pages[::2], pages[1::2]):
    spread = Image.new('RGB', (2*W,H))
    spread.paste(left, (0,0))
    spread.paste(right, (W,0))
    spreads.append(spread)
for pdf, images in zip(paths, [pages, spreads]):
    images[0].save(pdf, save_all=True, append_images=images[1:], resolution=203.2, quality=97)
for path, image in zip(image_paths, pages):
    image.save(path, quality=97)
