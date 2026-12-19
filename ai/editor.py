"""Render a local, standalone worksheet editor from image-space detections.

The approved editor in index.html supplies the UI and its pointer/keyboard
behaviour. Neither the sample page nor its sample selections are used.
"""
import base64
from html import escape
from io import BytesIO
import json
import math
from pathlib import Path
import re
from xml.etree import ElementTree as ET

TEMPLATE = Path(__file__).resolve().parents[1] / 'index.html'
WIDTH = 900

HELP = """
 <div class="guide">
    <div class="sample">云端视觉模型识别题目和批改痕迹，本地复核识别结果。重排卷按识别结果生成，请核对题干、数字和图表。编辑仅在当前页面生效。</div>
    <p><b>核对选题</b>　点击清单定位原题。橙色虚线表示批改痕迹不确定。点击垃圾桶或按 Delete 移除误选。</p>
    <p><b>补上漏题</b>　按 L 圈住漏选的题目，智能补全会匹配识别出的题目边界。按 R 可直接框选。</p>
    <p><b>调整范围</b>　拖动白点缩放边框，选「重圈」手绘轮廓，选「贴合题目」恢复整题。切换到重排卷检查内容是否完整，未识别的区域可能留白。</p>
    <p><b>确认与重练</b>　逐题确认后打开预览。预览默认包含未确认题，也可勾选「仅已确认」。点「恢复预选」可恢复初始检测结果。</p>
    <p class="subtle">V 选择　Esc 取消　方向键微调　⌘Z 撤销　⇧⌘Z 重做<br>滚轮翻页，⌘ / Ctrl + 滚轮缩放，空格拖动卷面。</p>
  </div>
"""

PREVIEW = """
  const items=list.map(b=>{
    const q=findQ(b.id);
    const heading=q?'原卷 · '+q.title:title(b);
    const instruction=q?.instruction?'<div class="instruction">'+q.instruction+'</div>':'';
    return '<section class="previewItem"><small>'+heading+'</small>'+instruction+crop(b,true,'pre')+'</section>';
  }).join('');
  const missing=list.some(b=>!b.id);
  if(missing)$('#preStatus').textContent='有选区未匹配题目，请先核对重排内容';
  $('#review').innerHTML=list.length?
    '<div class="previewPage"><h2>错题重练</h2><div class="student">姓名 __________　　日期 __________</div>'+items+'</div>':
    '<div class="empty">暂无已确认的题目</div>';
"""

STYLES = """
.card strong{overflow-wrap:anywhere;min-width:0}
.card .info .num{flex:none}
.previewItem small{display:block;color:#666e80;font-size:13px;margin-bottom:8px}
.previewItem{min-height:156px;padding:20px 0;break-inside:avoid}
.previewItem .instruction{font:17px/1.6 "Songti SC",SimSun,serif;margin-bottom:6px}
.previewItem svg{max-height:220mm}
.previewPage h2{letter-spacing:4px}
.previewPage .student{margin-bottom:26px}
#stats{flex-wrap:wrap}
.operatorAudit{margin:9px 0 0;font-size:13px;color:#4c4694}
.operatorAudit summary{cursor:pointer}
.operatorAudit p{margin:6px 0 0;padding:6px 10px;background:#f5f5ff;border-radius:7px;overflow-wrap:anywhere}
"""


def _replace_region(source, start, end, body):
    """Replace up to the following marker, failing loudly on template drift."""
    a = source.index(start)
    b = source.index(end, a + len(start))
    return source[:a] + body + source[b:]


def _template(height):
    src = TEMPLATE.read_text(encoding='utf-8')
    # Generated editors also run offline and inside the desktop app's srcdoc.
    assets = TEMPLATE.parent / 'demo'
    src = _replace_region(src, '<link rel="stylesheet" href="demo/scrollbars.css">', '<style>', '')
    src = src.replace('</style>', (assets / 'scrollbars.css').read_text(encoding='utf-8') + '</style>')
    src = src.replace('</script>', (assets / 'scrollbars.js').read_text(encoding='utf-8') + '</script>')
    src = _replace_region(src, '<template id="source">', 'const $=s=>',
                          "<script>\n'use strict';\nconst questions=__QUESTIONS__;\n")
    src = _replace_region(src, "const source=$('#source')", "const paper=$('#paper')", '')
    src = _replace_region(src, 'function initial(){', 'const palette=', """
function initial(){
  return questions.filter(q=>q.status!=='none')
    .map(q=>fromQuestion(q.id,q.status==='uncertain'?'uncertain':'ai'));
}
""")
    src = _replace_region(src, 'function title(b){', 'function news(text){', """
function title(b){
  return findQ(b.id)?.title || (b.poly?'自由选区':'矩形选区');
}
""")
    src = _replace_region(src, "  $('#stats').innerHTML=", "  $('#cards').innerHTML=", """
  const original=questions.filter(q=>q.status!=='none').length;
  $('#stats').innerHTML=icon('stars')+'AI 预选 <b>'+original+'</b> 题 <i class="pip"></i>'+
    (uncertain?'<span style="color:#ab620a">'+uncertain+' 题存疑</span>':'请核对重排卷');
""")
    src = _replace_region(src, ' <div class="guide">', '</dialog>', HELP)
    src = _replace_region(src, '   <div id="busy"', '\n  </div>', '')
    src = _replace_region(src, "  $('#busy').hidden=false", 'function preview(only){',
                          "  news('已恢复初始预选，可撤销');\n};\n")
    src = _replace_region(src, "  $('#review').innerHTML=", "\n}\n$('#only').onchange", PREVIEW)
    src = _replace_region(src, '#busy{', '#mobileList{', '')
    src = src.replace('</style>', STYLES + '</style>')
    for old, new in [
        ('<defs id="art"></defs>', '<defs id="art">__LAYERS__</defs>'),
        ('四年级数学单元练习', '扫描卷校对'),
        ('示例试卷', '云端视觉模型 + 本地复核'),
        ('小学数学模拟批改试卷', '扫描批改卷'),
        ('空白卷', '重排卷'),
        ('试试人工校对', '校对与重排'),
        ('用模拟识别结果重置示例，可撤销', '恢复原始检测结果，可撤销'),
        ('重新识别', '恢复预选'),
        ('按示例题目边界自动补全', '按识别出的题目边界自动补全'),
        ('点击选框修改范围，用「圈选」补上漏题', '点击选框修改范围，用「圈选」补上漏题。印刷前请核对重排卷。'),
        ('第 1 / 1 页', '扫描页'),
        ('1273', str(height)),
        ('demo', 'sourceBadge'),
        ("Math.min(900,b.w)*.8", "Math.min(900,b.w)*.94"),
    ]:
        if old not in src:
            raise ValueError(f'Editor template lacks {old!r}')
        src = src.replace(old, new)
    return src


def _check_svg(svg):
    """Allow local static drawings; never run OCR text as scripts or fetch links."""
    if not svg.strip():
        raise ValueError('Empty question drawing')
    tree = ET.fromstring('<svg xmlns:xlink="http://www.w3.org/1999/xlink">'+svg+'</svg>')
    for node in tree.iter():
        if node.tag.split('}')[-1].lower() not in {
            'svg','g','text','tspan','rect','circle','ellipse','line','path',
            'polyline','polygon','image','title','desc','defs','clippath','use'
        }:
            raise ValueError(f'Unsupported SVG node {node.tag}')
        for key, value in node.attrib.items():
            attr = key.split('}')[-1].lower()
            if attr.startswith('on') or (attr=='href' and not value.startswith(('#','data:image/png;base64,','data:image/jpeg;base64,'))):
                raise ValueError(f'Invalid SVG attribute {key}')
            if re.search(r'url\s*\(\s*[^#\s]', value, re.I):
                raise ValueError('External SVG resources are not supported')


def _audit(questions):
    notes=[]
    for q in questions:
        for change in q.get('operatorChecks',[]):
            left,right=change['operands']
            before=left+change['before']+right
            after=left+change['after']+right
            status=(before+' → '+after if change['applied'] else
                    '待核对，模型为 '+before+'，本地读作 '+after)
            notes.append('<p>'+escape(q['title']+'　'+status)+'<br>'+escape(change['reason'])+'</p>')
    if not notes:
        return ''
    return ('<details class="operatorAudit"><summary>本地 OCR · 运算符核对记录（'+str(len(notes))+
            '）</summary>'+''.join(notes)+'</details>')


def build(page, questions, output, model=None):
    """Write a private HTML file using cropped-page pixel coordinates for all input."""
    scale = WIDTH / page.width
    height = round(page.height*scale, 6)
    seen, data, drawings = set(), [], []
    groups=set()
    for raw in questions:
        q=raw.copy()
        # Whole-section scoring instructions don't apply to a subset of exercises.
        instruction=q.get('instruction','')
        q['instruction']=re.sub(r'[（(][^（）()]{0,30}(?:共|每)[^（）()]{0,20}\d+\s*分[）)]', '',instruction).strip()
        ident = str(q['id'])
        if not ident or ident in seen or q['status'] not in ('cross','uncertain','none'):
            raise ValueError(f'Invalid detection {ident!r}')
        seen.add(ident)
        x,y,w,h = (float(q[k]) for k in ('x','y','w','h'))
        if not all(map(math.isfinite, (x,y,w,h))) or min(x,y)<0 or min(w,h)<=0:
            raise ValueError(f'Invalid bounds for {ident!r}')
        _check_svg(q['svg'])
        group=(ident.split('-')[0],q.get('instruction',''))
        if group[1] and group not in groups:
            groups.add(group)
            above=max([a['y']+a['h'] for a in questions if a['y']<y and a['y']+a['h']<=y] or [0])
            fs=min(page.width/41, (y-above)*.70)
            if fs>page.width/85:
                prefix=group[0]+'．' if '-' in ident and not q.get('numberPending') else ''
                drawings.append(f'<text x="{page.width*.024}" y="{y-fs*.31}" font-size="{fs}" font-family="Songti SC,serif">{escape(prefix+group[1])}</text>')
        drawings.append(
            f'<svg x="{x}" y="{y}" width="{w}" height="{h}" overflow="hidden" '
            f'viewBox="0 0 {w} {h}">{q["svg"]}</svg>')
        data.append(dict(id=ident, title=escape(str(q['title'])), status=q['status'],
                         instruction=escape(str(q.get('instruction') or '')),
                         x=x*scale, y=y*scale, w=w*scale, h=h*scale))
    buf = BytesIO()
    page.convert('RGB').save(buf, format='JPEG', quality=94, subsampling=0)
    encoded = base64.b64encode(buf.getvalue()).decode('ascii')
    art = (
        f'<g id="markedSheet"><image width="{WIDTH}" height="{height}" '
        f'href="data:image/jpeg;base64,{encoded}"/></g>'
        f'<g id="blankSheet" transform="scale({scale})">{"".join(drawings)}</g>'
    )
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False).replace('<', r'\u003c')
    output = Path(output)
    output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    template=_template(height)
    anchor='<div class="stats row" id="stats"></div>'
    template=template.replace(anchor,anchor+_audit(questions),1)
    if model:
        template=template.replace('云端视觉模型 + 本地复核',escape(str(model))+' · 本地复核')
    html = template.replace('__QUESTIONS__', payload, 1).replace('__LAYERS__', art, 1)
    output.write_text(html, encoding='utf-8')
    output.chmod(0o600)
    return output
