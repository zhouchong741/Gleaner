"""Build the live editor from the trusted project template and a single page.

Only the inert drawings, question data and OCR audit are imported from a
recognition result. Never re-serve its <script> or arbitrary HTML to the app.
"""
from __future__ import annotations

import base64
from html import escape, unescape
import importlib.util
import json
import math
from pathlib import Path
import re
import unicodedata
from xml.etree import ElementTree as ET


def _local(path):
    spec = importlib.util.spec_from_file_location(
        '_shiti_' + Path(path).stem, Path(__file__).resolve().parents[1] / path
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_editor = _local('ai/editor.py')
_bridge = _local('demo/bridge.py')
_COMPARE_STYLE = Path(__file__).with_name('compare.css').read_text(encoding='utf-8')
_COMPARE_SCRIPT = Path(__file__).with_name('compare.js').read_text(encoding='utf-8')

_STYLE = """
#partial{color:#604ad3;width:100%;font-size:13px;background:#f1efff;margin-top:9px;height:32px}
.bottom #partial:not([hidden])+#finish{height:34px}
/* Keep the title and first card in place when all picks are confirmed or removed. */
#all:disabled{visibility:hidden}
#savePdf{height:39px;padding:0 16px;color:var(--main);background:var(--light);border-color:#dcd8ff}
#preview .dialogFoot{justify-content:flex-end}
#sourceNote{font-size:12px;color:#7062c9;display:block;margin:5px 0 0}
#sourceNote[hidden]{display:none}
.toolbar:has(#teacher) .segment button{padding:0 8px}
@media (min-width:901px) and (max-width:1125px){
  body:not(.paired-review) .toolbar:has(#teacher) .tools button span{display:none}
  body:not(.paired-review) .toolbar:has(#teacher) .tools button[data-tool]{width:31px}
  .toolbar:has(#teacher) .segment button{padding:0 6px}
}
@media (max-width:520px){
  .toolbar:has(#teacher) .segment button{padding:0 5px;font-size:12px}
}
"""

_VIEW = """
function switchView(clean, teacher){
  if(document.body.classList.contains('comparing'))window.setComparison(false);
  if (teacher!==undefined && hasTeacher) {
    useTeacher=!!teacher;
    parent.paperSource(useTeacher);
  }
  paintView(clean);
}
function paintView(clean){
  blank=clean;
  const target=!clean?'marked':useTeacher?'teacher':'blank';
  $('#pageArt use').setAttribute('href','#'+target+'Sheet');
  for(const btn of $$('.segment button')){
    const selected=btn.id===target && !document.body.classList.contains('comparing');
    btn.classList.toggle('on',selected);
    btn.setAttribute('aria-pressed',String(selected));
  }
  $('#sourceNote').hidden=!hasTeacher;
  $('#sourceNote').textContent='练习卷题面 · '+(useTeacher?'教师卷':'重排卷');
  renderCards();
}
"""

_VALIDATE = """
const hasTeacher=!!$('#teacherSheet');
let hasSavedBoxes=session.hasSavedBoxes ?? true;
let useTeacher=hasTeacher && !!session.teacher;
function safeDraft(list){
  const keys=new Set();
  return Array.isArray(list) && list.length<=5000 && list.every(b=>{
    if (!b || !Number.isSafeInteger(b.key) || b.key<1 || keys.has(b.key))return false;
    keys.add(b.key);
    if(!['manual','uncertain','ai'].includes(b.kind)||typeof b.ok!=='boolean')return false;
    if(b.id!=null && !questions.some(q=>q.id===b.id))return false;
    if(![b.x,b.y,b.w,b.h].every(Number.isFinite)||b.w<=0||b.h<=0)return false;
    if(b.x<-.1||b.y<-.1||b.x+b.w>W+.1||b.y+b.h>H+.1)return false;
    return b.poly==null || (Array.isArray(b.poly) && b.poly.length>=3 &&
      b.poly.every(p=>Array.isArray(p)&&p.length===2&&p.every(v=>Number.isFinite(v)&&v>=-.001&&v<=1.001)));
  });
}
const invalidDraft=session.boxes!=null && !safeDraft(session.boxes);
"""


def _drawing(document, teacher):
    start = document.index('<defs id="art">') + len('<defs id="art">')
    stop = document.index('</defs>', start)
    drawing = document[start:stop]
    _editor._check_svg(drawing)
    # Serialize the XML back to eliminate HTML parser ambiguities, including CDATA.
    layers = ET.fromstring('<svg>' + drawing + '</svg>')
    if [e.get('id') for e in layers] != ['markedSheet', 'blankSheet']:
        raise ValueError('扫描页缺少原卷或重排图层')
    allowed = {
        'class','cx','cy','d','fill','font-family','font-size','height','href','id',
        'lengthAdjust','overflow','r','rx','ry','stroke','stroke-width','text-anchor',
        'textLength','transform','viewBox','width','x','y','x1','y1','x2','y2',
        '{http://www.w3.org/XML/1998/namespace}space'
    }
    for item in layers.iter():
        if item.tag not in {'svg','g','image','text','tspan','rect','path','circle','ellipse','line'}:
            raise ValueError('试卷绘图包含不支持的节点')
        if item.attrib.keys() - allowed or ('id' in item.attrib and item not in layers):
            raise ValueError('试卷绘图包含不支持的属性')
    image = layers[0].find('image')
    if image is None or float(image.get('width')) != _editor.WIDTH:
        raise ValueError('原卷宽度与坐标不匹配')
    height = float(image.get('height'))
    if not math.isfinite(height) or height <= 0:
        raise ValueError('试卷高度无效')
    if teacher is not None:
        raw = Path(teacher).read_bytes()
        if not raw.startswith(b'\x89PNG\r\n\x1a\n'):
            raise ValueError('教师卷需要已对齐的 PNG 页面')
        layer = ET.SubElement(layers, 'g', id='teacherSheet')
        ET.SubElement(layer, 'image', width=str(_editor.WIDTH), height=str(height),
                      href='data:image/png;base64,' + base64.b64encode(raw).decode('ascii'))
    return ''.join(ET.tostring(e, encoding='unicode') for e in layers), height


def section_titles(questions, source, report):
    """Recover printed section labels without renumbering saved selections or notes."""
    if not any(q.get('numberPending') for q in report['questions']):
        return
    path = source.with_name('response.json')
    if not path.is_file() or path.is_symlink():
        return
    try:
        response = json.loads(path.read_text(encoding='utf-8'))
        if (not report['run']['sha256'] or response['run']['sha256'] != report['run']['sha256']
                or response['run']['provider'] != 'deepseek'):
            return
        rows = response['questions']
        if not isinstance(rows, list) or len(rows) != len(questions):
            return
    except (OSError, ValueError, TypeError, KeyError):
        return
    for i, (q, saved, row) in enumerate(zip(questions, report['questions'], rows), 1):
        if (not saved.get('numberPending') or q['id'] != saved['id'] or q['id'] != f'0-0-{i}'
                or not isinstance(row, dict) or not isinstance(row.get('id'), str)):
            continue
        # Only these printed section names and digits are allowed into the UI.
        label = unicodedata.normalize('NFKC', row['id']).strip()
        match = re.fullmatch(
            r'(单项选择题|多项选择题|单选题|多选题|选择题|填空题|判断题|计算题|口算题|应用题|解答题|阅读理解|解决问题)'
            r'[\s、.:_—–−-]*第?[(]?([0-9]{1,4})[)]?题?', label)
        if match:
            q['title'] = f'{match[1]} · 第 {match[2]} 题'


def _questions(document, height):
    anchor = '\nconst questions='
    start = document.index(anchor) + len(anchor)
    values, _ = json.JSONDecoder().raw_decode(document, start)
    result = []
    seen = set()
    for q in values:
        ident = q['id']
        if (not isinstance(ident,str) or not ident or len(ident)>96 or ident in seen
                or ident in {'__proto__','constructor','prototype'} or re.search(r"""[<>&"'`\\\x00-\x1f]""", ident)):
            raise ValueError('题号无效或重复')
        seen.add(ident)
        x,y,w,h = (float(q[k]) for k in ('x','y','w','h'))
        if (not all(map(math.isfinite,(x,y,w,h))) or min(x,y)<0 or min(w,h)<=0
                or x+w>_editor.WIDTH+.1 or y+h>height+.1 or q['status'] not in ('cross','none','uncertain')):
            raise ValueError('题目区域超出当前扫描页')
        result.append(dict(id=ident, title=escape(unescape(q['title'])),
                           status=q['status'], instruction=escape(unescape(q.get('instruction') or '')),
                           x=x, y=y, w=w, h=h))
    return result


def build(source: Path, teacher: Path | None = None) -> tuple[str, list]:
    """Return the srcdoc string and question list in 900-unit editor coordinates."""
    source = Path(source)
    document = source.read_text(encoding='utf-8')
    drawing, height = _drawing(document, teacher)
    questions = _questions(document, height)
    html = _editor._template(height)
    start = html.index('<div class="row brand">')
    end = html.index('<button id="helpBtn"', start)
    html = html[:start] + html[end:]

    def patch(old, new):
        nonlocal html
        if html.count(old) != 1:
            raise ValueError(f'无法匹配校对模板 {old[:35]}')
        html = html.replace(old, new, 1)

    # The app bar shows the exam name. Keep the page name in the document title.
    patch('<title>', '<title id="pageTitle">')
    patch('</style>',_bridge.STYLE+_STYLE+_COMPARE_STYLE+'</style>')
    # Preview and help are in the app shell. Restore belongs to the edited list.
    for button in ('previewBtn', 'reset', 'helpBtn'):
        patch(f'<button id="{button}"', f'<button hidden id="{button}"')
    patch('预览复习卷', '本页预览')
    patch('<h2>复习卷预览</h2>', '<h2>本页预览</h2><span class="subtle">仅导出或打印当前页选题</span>')
    patch('<button class="secondary close">继续编辑</button>', '')
    patch('<button class="primary" id="print"><i data-i="print"></i>打印 / 存为 PDF</button>',
          '<button class="secondary" id="savePdf">导出 PDF</button><button class="primary" id="print"><i data-i="print"></i>直接打印</button>')
    patch("$('#print').disabled=!list.length;", "$('#savePdf').disabled=$('#print').disabled=!list.length;")
    patch("$('#print').onclick=()=>window.print();", """
function desktopOutput(pdf){
  parent.shitiPrintEditor(boxes.filter(b=>!$('#only').checked||b.ok),useTeacher,pdf)
}
$('#print').onclick=()=>desktopOutput(false);
$('#savePdf').onclick=()=>desktopOutput(true);
""")
    patch('<button id="redraw"', '<button id="correctText" title="校正重排题面"><i data-i="pen"></i>改题面</button><button id="redraw"')
    patch("$('#align').disabled=!match(b);", "$('#align').disabled=!match(b);$('#correctText').hidden=!b.id;")
    patch('编辑仅在当前页面生效。','选区更改会保存为草稿，确认后收入错题本。')
    patch('逐题确认后打开预览。预览默认包含未确认题，也可勾选「仅已确认」。点「恢复预选」可恢复初始检测结果。',
          '点击「完成校对」将本页清单收录到错题本。需要打印时，点右上方的「预览」「导出 PDF」或「直接打印」。修改选框后可在清单底部恢复预选。')
    patch('点击选框修改范围，用「圈选」补上漏题。印刷前请核对重排卷。','点选框可调整范围，用「圈选」补题。请先删除误选，再确认本页。')
    if teacher is not None:
        patch('<button id="blank">重排卷</button>', '<button id="blank" title="选用重排题面">重排卷</button><button id="teacher" title="选用对齐后的原卷原题">教师卷</button>')
        patch('切换到重排卷检查内容是否完整，未识别的区域可能留白。','左侧调整选框，右侧同步核对原版。点击缩放百分比可在适应宽度和原始大小间切换。可在错题本校正已收录题目的文字。')
    patch('<div class="stats row" id="stats"></div>', '<div class="stats row" id="stats"></div><span id="sourceNote" hidden></span>__OP_AUDIT__')
    js = _bridge.START.replace('let boxes = session.boxes == null ? initial()', _VALIDATE+"""
// Assign the original keys once so restoring a box also restores its match.
const detected=initial();
parent.identifySelections(detected,invalidDraft?[]:session.boxes||[]);
const byKey=new Map(detected.map(b=>[b.key,b]));
function changedSelection(){
  return boxes.length!==detected.length||boxes.some(b=>{
    const pick=byKey.get(b.key);
    return !pick||b.poly||['id','x','y','w','h'].some(k=>pick[k]!==b[k]);
  });
}
let boxes = session.boxes == null || invalidDraft ? structuredClone(detected)""")
    # Persist fresh IDs inside editor undo snapshots too. Original detected
    # keys survive reset and manually redrawn boxes keep their own identity.
    js = js.replace('const next = JSON.stringify(boxes);',
                    'parent.identifySelections(boxes); const next = JSON.stringify(boxes);')
    patch('noticeTimer,boxes=initial();', 'noticeTimer;\n' + js)
    patch('function refresh(){','function refresh(){\n  saveDraft();\n  $("#reset").hidden=!changedSelection();')
    # Reset only this page's selection, preserving zoom, source, layout and undo.
    html = _editor._replace_region(html, "$('#reset').onclick=", 'function preview(only){', """
$('.bottom .row').append($('#reset'));
$('#reset').onclick=()=>{if(!gesture&&changedSelection())parent.askRestorePicks()};
window.restorePicks=()=>{
  if(gesture||!changedSelection())return;
  commit();
  boxes=structuredClone(detected);
  active=null;
  setMode('move');
  refresh();
  news('已恢复本页预选，可撤销');
};
""")
    patch("$('#finish').disabled=!n;", '')
    patch('<button id="finish"', '<button id="partial" hidden></button><button id="finish"')
    patch("$('#count').textContent=n;", """$('#count').textContent=n;
  $('#partial').hidden=!ok||ok===n;
  $('#partial').textContent='仅收录已确认的 '+ok+' 道，保留待核对';""")
    patch("(ok===n&&n?'查看已确认的复习卷':'全部确认并预览')+icon('arrow')",
          """(!n && hasSavedBoxes ? '清空本页错题'
     : !session.nextReview ? '完成校对'+icon('check')
     : (!n ? '本页无错题，继续' : ok===n ? '继续校对下一页' : '确认并继续')+icon('arrow'))""")
    patch("$('#finish').onclick=()=>{confirmAll();preview(true)};", """
$('#finish').onclick=async ()=>{
  if(gesture||window.frameElement.inert)return;
  if(!boxes.length && hasSavedBoxes && !window.confirm('将从错题本移除此页的全部错题。确认清空吗？'))return;
  if(boxes.some(b=>!b.ok))confirmAll();
  if(await parent.paperCommit(copy(boxes))){
    // The final page stays mounted. A later removal must still ask before clearing.
    hasSavedBoxes=boxes.length>0;
    if(!hasSavedBoxes)renderCards();
  }else if(window.frameElement?.isConnected){
    // The commit can still be awaiting a receipt in the parent.
    hasSavedBoxes=parent.paperStart().hasSavedBoxes;
  }
};
$('#partial').onclick=()=>{if(!gesture)parent.paperCommit(copy(boxes),true)};
""")
    patch("(uncertain?'<span style=\"color:#ab620a\">'+uncertain+' 题存疑</span>':'请核对重排卷')",
          "(n>ok?'<span style=\"color:#ab620a\">'+(n-ok)+' 题待核对</span>':n?'已全部确认':'未选题')")
    html = _editor._replace_region(html,'function switchView(clean){','// Store freehand',_VIEW)
    patch("clean?'blankSheet':'markedSheet'","clean?(useTeacher?'teacherSheet':'blankSheet'):'markedSheet'")
    patch("$('#blank').onclick=()=>switchView(true);",
          "$('#blank').onclick=()=>switchView(true,false);\nif(hasTeacher)$('#teacher').onclick=()=>switchView(true,true);")
    patch("if(missing)$('#preStatus')", "if(missing&&!useTeacher)$('#preStatus')")
    patch("$('#review').innerHTML=list.length?", """if(hasTeacher)$('#preStatus').textContent=(useTeacher?'教师卷':'重排卷')+' · '+$('#preStatus').textContent;
  $('#review').innerHTML=list.length?""")
    patch('setZoom(null);setMode(\'move\');refresh();', _bridge.READY + """
if(session.title) $('#pageTitle').textContent=session.title;
if(invalidDraft) news('草稿与本页不符，暂时显示原始预选。');
""" + _COMPARE_SCRIPT)
    # Scroll to the first pending question without covering the paper with
    # editing controls. A direct jump from the mistake book still selects it.
    patch('if(target) choose(target.key,true);','if(target&&!session.revealOnly) choose(target.key,true);')

    report = source.with_name('review.json')
    audit = ''
    if report.is_file():
        info = json.loads(report.read_text(encoding='utf-8'))
        section_titles(questions, source, info)
        audit = _editor._audit(info['questions'])
    packed = json.dumps(questions,ensure_ascii=False,allow_nan=False).replace('<',r'\u003c')
    inserts = {'__OP_AUDIT__':audit,'__QUESTIONS__':packed,'__LAYERS__':drawing}
    html = re.sub('|'.join(inserts),lambda m:inserts[m[0]],html)
    return html, questions
