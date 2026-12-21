// Output actions always refer to the visible scope. No network recognition,
// confirmation changes or changes to the user's quiz selection on export.
function outputButtons(pdf,print,enabled=true,ids=false){
 const props=(id,title)=>(enabled?'':'disabled ')+(ids?'id="'+id+'" ':'')+'title="'+title+'"'
 return btn(pdf,'导出 PDF','file','output-pdf',props('pdfExport','保存 A4 练习卷 · '+shortcutKey+'S'))+
        btn(print,'直接打印','printer','primary output-print',props('print','打开系统打印窗口 · '+shortcutKey+'P'))
}
function originalPlan(p,items){
 return {boxes:items,options:{title:p.subject+'错题重练 · 原版 '+items.length+' 题',originalOnly:true}}
}
function printMarkup(boxes,options){
 return options.originalOnly||options.practice||options.quizSheet?originalSheets(boxes,options):sheets(boxes,options)
}
// An edited draft must never silently resurrect a removed or moved question.
function sameRegion(a,b){
 return a&&b&&a.key===b.key&&['x','y','w','h'].every(k=>a[k]===b[k])
}
function confirmedFor(p){
 if(!p.questions)return []
 const st=state(p)
 if(st.draft==null)return st.boxes
 const live=new Map(st.draft.map(b=>[b.key,b]))
 return st.boxes.filter(b=>{
  const d=live.get(b.key)
  return d?.ok&&sameRegion(d,b)&&d.id===b.id&&JSON.stringify(d.poly)===JSON.stringify(b.poly)
 })
}
function examPlan(p){
 const pages=examPages(p)
 const raw=pages.flatMap(q=>confirmedFor(q).map(b=>({...b,pid:q.id})))
 const rows=mixRows(raw)
 const boxes=rows.map(r=>r.mode==='original'?r.original:r.b)
 return {raw,rows,boxes,pendingPages:pages.filter(q=>!q.questions||state(q).draft!=null)}
}
function examScopeDetail(plan){
 if(!plan.rows.length)return plan.pendingPages.length?'请先确认错题':'本卷暂无错题'
 return plan.rows.length+' 题 · '+mixName(plan.rows)
}
function previewLink(p,plan){
 const detail=examScopeDetail(plan)
 return btn('previewExam:'+p.id,icon('eye',16)+`<span>预览<span class="scope-detail"> · ${detail}</span></span>`,'','link output-scope',
   `data-preview-id="${p.id}" title="${plan.rows.length?'预览并切换题面 · '+detail:detail}" ${plan.rows.length?'':'disabled'}`)
}
function updateScopeLabels(){
 if(route==='spark'&&current)refreshProofRetry(current)
 for(const el of $$('[data-preview-id]')){
  const p=findPage(el.dataset.previewId)
  if(!p)continue
  const plan=examPlan(p)
  const detail=examScopeDetail(plan)
  el.querySelector('.scope-detail').textContent=' · '+detail
  el.title=plan.rows.length?'预览并切换题面 · '+detail:detail
  el.disabled=!plan.rows.length
 }
}
function examOutputs(p,plan){
 return outputButtons('exportExam:'+p.id,'printExam:'+p.id,!!plan.boxes.length)
}
function askRestorePicks(){
 if(busy||route!=='spark'||$('.dialog'))return
 modal('恢复本页预选？','<p>将恢复 AI 最初选出的题目。本页手动增删、调整的选框和确认状态会重置，可用 '+shortcutKey+'Z 撤销。</p>',
  btn('close','取消')+btn('restorePicks','恢复预选','reset','primary'),'small restore-picks')
 $('.restore-picks').dataset.page=current.id
}
function refreshProofActions(){
 const bar=$('.proof-actions')
 if(!bar||route!=='spark')return
 const plan=examPlan(current)
 updateScopeLabels()
 for(const button of bar.querySelectorAll('.output-print,.output-pdf'))button.disabled=!plan.boxes.length
}
function examTools(pages,options={}){
 const p=pages[0]
 const target=options.focus||p
 // The thumbnail opens the paper. Layout belongs to the practice preview.
 const hasRecord=q=>q.questions||q.aiTasks||q.recoverAI
 const recorded=pages.find(hasRecord)
 const record=recorded?btn('runInfo:'+(hasRecord(target)?target:recorded).id,'识别记录','info'):''
 const manage=options.manage?'<hr>'+btn('rename:'+p.id,'重命名','pencil')+
  btn('removePaper:'+p.id,'删除整卷','trash','paper-remove','title="删除整份试卷"'):''
 const originals=(pages.some(q=>q.body)?sourceButton(target,pages):'')+matchButton(pages)
 const scans=(options.continuing?'':btn('again:'+p.id,'续扫一页','plus'))+
  (options.manage?btn('viewScans:'+p.id,'查看扫描原卷','eye'):'')+btn('paperPDF:'+p.id,'导出扫描原卷','papers')
 return moreActions([(options.edit||'')+record,originals,scans].filter(Boolean).join('<hr>')+manage)
}
function cardActions(pages){
 const p=pages[0],plan=examPlan(p),multi=pages.length>1
 const next=plan.pendingPages[0]||p
 const needsOverview=multi&&examPending(pages).length
 const action=needsOverview?'exam:'+p.id:'correct:'+next.id
 const text=needsOverview?'处理整卷':!next.questions?'继续处理':'继续校对'
 const edit=plan.pendingPages.length?btn(action,text,needsOverview?'papers':next.questions?'pencil':'scan',plan.boxes.length?'':'primary'):''
 return (plan.boxes.length?previewLink(p,plan)+examOutputs(p,plan):edit)+
  examTools(pages,{manage:true,edit:plan.boxes.length?edit:''})
}
async function withSources(pages,fn){
 const ready=prepareSources(pages)
 if(ready){
  busy=true
  const pending=setTimeout(()=>toast('正在读取本机原题…'),380)
  try{await ready}
  finally{clearTimeout(pending);busy=false}
  updateScopeLabels()
 }
 return fn()
}
function practicePreview(p){
 return withSources(examPages(p),()=>{
  const {raw,pendingPages}=examPlan(p)
  if(!raw.length)return toast(pendingPages.length?'请先在清单中确认本卷的错题':'本卷没有已确认的错题')
  const next=pendingPages[0]||p
  const single=route==='spark'&&examPages(p).length>1&&draft(p).length?
    btn('singlePreview:'+p.id,'仅预览第 '+p.part+' 页','file'):''
  const tools=moreActions(btn('correct:'+next.id,pendingPages.length?'继续校对':'返回校对','pencil')+single+
    btn('examQuiz:'+p.id,'自选题目与排版','quiz')+sourceButton(p,examPages(p))+matchButton(examPages(p)))
  const notice=pendingPages.length?`<p class="practice-warning">还有 ${pendingPages.length} 页未完成校对。仅包含已确认的 ${raw.length} 道题。</p>`:''
  openMixedPreview(p,raw,{tools,actions:outputButtons('exportExam:'+p.id,'printExam:'+p.id),notice})
 })
}
function printExam(p,pdf){
 if($('.mixed-preview'))return previewOutput(pdf)
 return withSources(examPages(p),()=>{
  const plan=examPlan(p)
  if(!plan.rows.length)return toast(plan.pendingPages.length?'请先确认本卷的错题':'本卷没有已确认的错题')
  if(plan.pendingPages.length)return practicePreview(p)
  return outputPlan(composePlan(plan.rows,p),pdf)
 }).catch(showError)
}
function previewPage(p){
 if(!draft(p).length)return toast('本页没有已选题目')
 return withSources([p],()=>openMixedPreview(p,draft(p).map(b=>({...b,pid:p.id})),{
  single:true,tools:moreActions(btn('previewExam:'+p.id,'预览本卷练习','papers')+sourceButton(p)),
  actions:outputButtons('exportExam:'+p.id,'printExam:'+p.id),
  notice:state(p).draft?'<p class="practice-warning">仅本页，包含清单中未确认的选题。勾选「仅已确认」可筛选。</p>':''
 }))
}
