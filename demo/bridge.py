"""Adapt the saved, reviewed scan editor for the demo's same-origin srcdoc."""

from pathlib import Path


SOURCE = (Path(__file__).resolve().parents[1]
          / "output/ai-test/optimized/verify/checked.html")


STYLE = """
#float{white-space:nowrap}
@media (max-width:520px){#float button .ic{display:none}#float button{padding:0 4px;font-size:12px}}
header{height:54px;padding:0 18px;gap:5px}
header h1{font-size:15px}
header button{font-size:13px;height:34px}
#previewBtn{padding:0 13px;height:34px}
.toolbar{min-height:51px;padding:7px 15px}
.asideHeader{padding:15px 17px 12px}
.stats{margin-top:7px}
.operatorAudit{margin-top:6px;font-size:12px}
#cards{padding:2px 15px 12px}
.card{margin-bottom:9px;padding:8px 11px}
.card .info{gap:6px}
.cut{margin-top:5px;min-height:34px}
.bottom{padding:12px 17px 16px}
.bottom .primary{margin-top:10px;height:40px}
.hint{min-height:34px;padding:6px 14px}
@media (min-width:901px) and (max-width:1150px){
  :root{--side:clamp(294px,31vw,324px)}
  .toolbar{gap:4px;padding:7px 10px}
  .tools button span{display:inline}
  .tools button[data-tool]{width:auto;gap:4px;padding:0 7px;font-size:13px}
  .toolbar .icon{width:28px}
  .segment button{padding:0 8px}
  .zoom .scale{min-width:42px;padding:0 3px}
  .toolbar .sep{margin:0 3px}
  #cards{padding-inline:12px}
  .card .info{gap:5px}
}
@media (max-width:900px){
  aside{top:54px}
  header{padding:0 10px}
}
@media (max-width:660px){
  header{padding:0 7px;gap:3px}
  .toolbar{padding:5px 8px}
  #previewBtn{padding:0 9px}
}
"""


START = """
const session = parent.paperStart();
let boxes = session.boxes == null ? initial() : structuredClone(session.boxes);
seq = Math.max(seq, ...boxes.map(b=>b.key));
let lastDraft = JSON.stringify(boxes);
function saveDraft(){
  if(gesture) return;
  const next = JSON.stringify(boxes);
  if(next===lastDraft) return;
  parent.paperDraft(JSON.parse(next));
  lastDraft = next;
}
"""


FINISH = """
$('#finish').onclick=()=>{
  if(gesture) return;
  if(!boxes.length && !window.confirm('当前没有选题，继续将从错题本移除本张试卷的全部错题。确认清空吗？')) return;
  confirmAll();
  parent.paperCommit(copy(boxes));
};
"""


READY = """
parent.applyCorrections(document);
$('#correctText').onclick=()=>{
  const b=selected();
  if(b?.id)parent.editText(b.id);
};
setZoom(null);
switchView(!!session.blank);
setMode('move');
refresh();
if(session.focus!=null||session.focusKey!=null){
  const target=boxes.find(b=>b.key===session.focusKey&&b.id===session.focus)||boxes.find(b=>b.id===session.focus);
  if(target) choose(target.key,true);
  const area=target || findQ(session.focus);
  if(area) requestAnimationFrame(()=>{reveal(area);listFocus()});
}
"""


def build() -> str:
    """Return a self-contained editor, failing visibly if the saved template changes."""
    html = SOURCE.read_text(encoding="utf-8")

    def replace(old, new):
        nonlocal html
        if html.count(old) != 1:
            raise ValueError(f"校对页模板已变化，无法定位 {old[:55]!r}")
        html = html.replace(old, new, 1)

    start = html.index('<div class="row brand">')
    end = html.index('<div class="spacer">', start)
    html = html[:start] + '<h1>二年级数学 · 第五单元</h1>\n  ' + html[end:]
    replace("</style>", STYLE + "</style>")
    replace('<button id="redraw"', '<button id="correctText" title="校正空白题文字与答案"><i data-i="pen"></i>改题面</button><button id="redraw"')
    replace("$('#align').disabled=!match(b);", "$('#align').disabled=!match(b);$('#correctText').hidden=!b.id;")
    replace("编辑仅在当前页面生效。", "选区自动保存为草稿。点「确认并更新错题本」可将清单中的全部题目收入错题本。")
    replace("noticeTimer,boxes=initial();", "noticeTimer;\n" + START)
    replace(".map(q=>fromQuestion(q.id,q.status==='uncertain'?'uncertain':'ai'));",
            ".map(q=>({...fromQuestion(q.id,q.status==='uncertain'?'uncertain':'ai'),ok:q.status==='cross'}));")
    replace("function refresh(){", "function refresh(){\n  saveDraft();")
    replace("$('#finish').disabled=!n;", "")
    replace('点击选框修改范围，用「圈选」补上漏题。印刷前请核对重排卷。','点选框可改范围和题面，用「圈选」补题。打印前请核对重排卷。')
    replace("(ok===n&&n?'查看已确认的复习卷':'全部确认并预览')", "'确认并更新错题本'")
    replace("$('#finish').onclick=()=>{confirmAll();preview(true)};", FINISH)
    replace("setZoom(null);setMode('move');refresh();", READY)
    return html
