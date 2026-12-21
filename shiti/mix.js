// Printing is a separate, reversible choice. The original review, crop boxes
// and confirmed-question list are never modified by the source switcher.
const printMatches=new Map(), livePreviews=new WeakMap()
// A quiz survives navigation. A preview lasts until its dialog closes.
// Direct book and exam output never inherit either set of overrides.
const quizOverrides=new WeakMap()
function quizChoices(){
 if(!quizOverrides.has(quiz))quizOverrides.set(quiz,new Map())
 return quizOverrides.get(quiz)
}
const printKey=b=>b.localKey??b.key
const asLocal=b=>({...b,key:printKey(b)})
function printIdentity(p,b){
 return JSON.stringify([p.id,p.body,p.teacher?.version,printKey(b),b.id,b.x,b.y,b.w,b.h,b.poly])
}
const printStamp=p=>JSON.stringify(draft(p).map(b=>printIdentity(p,b)))
// Automatic results describe the initial scan boxes. Dropping a different
// question is harmless, but a manual edit to this crop must take priority.
function autoReport(p){
 const report=p.autoMatch
 return p.teacher&&report?.body===p.body&&report?.version===p.teacher.version?report:null
}
function autoItem(report,b){
 if(!report||b.poly||b.kind==='manual')return null
 return report.items?.find(item=>item.key===b.key&&item.from?.id===b.id&&sameRegion(item.from,b))
}
function currentPrintMatch(p){
 const entry=printMatches.get(p.id)
 if(entry?.page&&entry.stamp===printStamp(p))return entry.page
 const report=autoReport(p)
 if(!report?.items)return null
 const items=draft(p).map(b=>autoItem(report,b))
 return items.length&&items.every(Boolean)?{...report,items}:null
}
function cachePrintMatches(result){
 for(const page of result.pages){
  const p=findPage(page.id)
  if(p?.questions&&p.teacher?.version===page.version)
   printMatches.set(p.id,{stamp:printStamp(p),page})
 }
}
// This endpoint can only read an exact on-disk match. It cannot invoke the
// model. An old response must not override a new crop or a new PDF.
function prepareSources(pages){
 const jobs=new Set(),groups=new Map()
 const layers=prepareLayers(pages)
 if(layers)jobs.add(layers)
 for(const p of new Set(pages)){
  const pending=prepareTypography(p)
  if(pending)jobs.add(pending)
 }
 for(const p of comparable([...new Set(pages)])){
  const stamp=printStamp(p),entry=printMatches.get(p.id)
  if(entry?.stamp===stamp){
   if(entry.pending)jobs.add(entry.pending)
   continue
  }
  if(!groups.has(p.group))groups.set(p.group,[])
  groups.get(p.group).push({p,stamp})
 }
 for(const group of groups.values()){
  const pending=(async()=>{
   try{
    await flush()
    if(!group.every(({p,stamp})=>p===findPage(p.id)&&printStamp(p)===stamp))return
    const pages=group.map(({p})=>({id:p.id,version:p.teacher.version,body:p.body,keys:draft(p).map(b=>b.key)}))
    const result=await request('previewSources',{id:pages[0].id,pages,rev})
    for(const {p,stamp} of group){
     if(printMatches.get(p.id)?.pending!==pending||p!==findPage(p.id)||printStamp(p)!==stamp)continue
     const page=result.pages.find(r=>r.id===p.id&&r.version===p.teacher.version)
     printMatches.set(p.id,{stamp,page,retry:result.retries?.[p.id],failed:result.failed?.includes(p.id),bands:result.bands?.[p.id]})
    }
   }finally{
    for(const {p} of group)if(printMatches.get(p.id)?.pending===pending)printMatches.delete(p.id)
   }
  })()
  for(const {p,stamp} of group)printMatches.set(p.id,{pending,stamp})
  jobs.add(pending)
 }
 return jobs.size?Promise.all(jobs):null
}
function printRow(b,choices){
 const p=findPage(b.pid),local=asLocal(b),st=state(p)
 const id=printIdentity(p,b),info=meta(b)
 let original=null,note=''
 if(p.teacher){
  const stored=st.originalRun
  const saved=stored?.version===p.teacher.version?stored.items.find(it=>it.pid===p.id&&it.key===local.key):null
  const entry=printMatches.get(p.id)
  const cached=entry?.page&&entry.stamp===printStamp(p)&&draft(p).some(d=>printIdentity(p,d)===id)?
    entry.page.items.find(it=>it.pid===p.id&&it.key===local.key):null
  const report=autoReport(p)
  const match=cached||(sameRegion(saved,local)?saved:autoItem(report,local))
  if(match?.matched&&!b.poly&&!selectedParts(p,local).length)original={...b,...match,printLayer:'teacherSheet'+p.id}
  else{
   // A failed match affects the crop confidence, not the user's chosen source.
   if(match&&!match.matched)note='未定位原题，请核对'
   else if(report?.failed&&!b.poly&&b.kind!=='manual')note='匹配未完成，请核对'
   else if(!p.teacher.reliable)note='原卷对齐待核对'
   original={...b,part:p.part,title:info.topic||info.title,instruction:info.instruction,printLayer:'teacherSheet'+p.id}
   // Keep reviewed matches, lassos, and every hand-adjusted crop exact.
   if(!match&&!b.poly&&b.kind!=='manual'&&entry?.bands&&entry.stamp===printStamp(p)
      &&['x','y','w','h'].every(k=>info[k]===b[k]))
    original.printTrim=originalPrintTrim(b,p.height,entry.bands)
  }
 }
 const mode=original?(choices?.get(id)??(selectedTeacher(p)?'original':'ai')):'ai'
 return {id,p,b,original,mode,choices,note,label:original?.title||info.topic||info.title||'自选题'}
}
function mixRows(boxes,choices){
 return boxes.map(b=>printRow(b,choices))
}
function mixCount(rows){return rows.filter(row=>row.mode==='original').length}
function mixName(rows){
 const n=mixCount(rows)
 return !n?'AI 整理':n===rows.length?'原卷原题':'混合打印'
}
// The alternate contributes dimensions and text metrics only. Its SVG layer,
// polygon and page content must never be referenced by the print document.
function quizMeasureItem(item){
 const {pid,id,part,x,w,title,instruction}=item
 const {y,h}=item.printTrim||item
 return {pid,id,part,x,y,w,h,title,instruction}
}
function composePlan(rows,p,quizOptions=null){
 const alternatives=quizOptions?.quizSheet?[]:null
 const boxes=rows.map(row=>{
  const original=row.mode==='original'
  if(original&&!alternatives)return row.original
  const ai=aiPrintItem(row.p,asLocal(row.b),!!quizOptions?.showNumber)
  row.ai=ai
  if(alternatives)alternatives.push(row.original?quizMeasureItem(original?ai:row.original):null)
  row.warning=ai.needsReview?(ai.reviewNote||'请核对题面'):''
  return original?row.original:ai
 })
 const options=alternatives?{...quizOptions,alternatives}:quizOptions?{...quizOptions}:
  rows.length&&mixCount(rows)===rows.length?originalPlan(p,boxes).options:
  {practice:true,title:p.subject+'错题重练 · '+(mixCount(rows)?'混合':'AI 整理')+' '+rows.length+' 题'}
 return {boxes,options,rows,rebuild:()=>composePlan(rows,p,quizOptions)}
}
function mixSwitch(mode,available,index=null,style=''){
 const all=index===null,scope=all?'整卷':'第 '+(index+1)+' 题'
 const label=(full,short)=>style==='bulk'?'全部'+(short==='AI'?' AI':short):
  style==='preview'&&short==='AI'?full:all?full:short
 const option=(value,full,short)=>`<button type="button" data-mode="${value}" aria-label="${scope} · ${full}" aria-pressed="${mode===value}" ${value==='original'&&!available?'disabled':''}>${label(full,short)}</button>`
 return `<div class="mix-switch ${all?'mix-global':'mix-local'}" role="group" aria-label="${scope}题面来源">${option('original','原卷原题','原题')}${option('ai','AI 整理','AI')}</div>`
}
function globalSwitch(rows,bulk=false){
 const n=mixCount(rows)
 return mixSwitch(n===0?'ai':n===rows.length?'original':'mixed',rows.some(r=>r.original),null,bulk?'bulk':'')
}
function mixInfo(rows){
 const n=mixCount(rows)
 return n&&n!==rows.length?`混合打印 · 原题 ${n} 道 · AI ${rows.length-n} 道`:mixName(rows)+' · '+rows.length+' 道'
}
function mixNote(row){
 return printBlocker(row)||(reviewConfirmed(row)?'':reviewReason(row))
}
function mixSidebar(rows){
 const missing=rows.filter(r=>!r.original).length
 const noPDF=!rows.some(r=>r.p.teacher)
 const intro=!rows.length?'本页暂无已确认题目':noPDF?'未添加原卷，已使用 AI 整理':
  missing?missing+' 道无可用原题，已使用 AI 整理':'每道题可以单独切换题面'
 return `<div class="mix-list-head"><b>逐题选择</b><small>${intro}</small></div><div class="mix-list">
 ${rows.map((r,i)=>{
  const note=mixNote(r)
  return `<div class="mix-item" data-mix-index="${i}"><button class="mix-locate" type="button" title="定位第 ${i+1} 题" aria-label="定位第 ${i+1} 题"><span>${i+1}</span><b>${esc(r.label)}</b></button>
   ${mixSwitch(r.mode,!!r.original,i)}
   ${note?`<small class="mix-note">${esc(note)}</small>`:''}</div>`
 }).join('')}</div>`
}
function mixTools(rows){
 return `<div class="mix-controls"><span>题面来源</span>${globalSwitch(rows)}
  <span class="mix-stat" role="status">${mixInfo(rows)}</span></div>`
}
function openMixedPreview(p,boxes,{tools,actions,notice='',details='',single=false}){
 const source=!!details
 const choices=new Map()
 const context={p,boxes,choices,rows:mixRows(boxes,choices),single,only:false,source}
 modal(source?'原题匹配结果':single?'本页预览':'练习卷预览',
  `<section class="mix-work"><div class="mix-head"></div><div class="mix-body">
    <div class="mix-paper" tabindex="0" aria-label="练习卷预览">${notice}<div class="print-preview"></div></div>
    <aside class="mix-side" aria-label="逐题选择题面"></aside></div></section>${details}`,
  tools+'<span class="output-info"></span>'+actions,(source?'source-report ':'')+'practice-preview mixed-preview')
 const el=$('.mixed-preview')
 livePreviews.set(el,context)
 // A saved match can open this dialog before any exercise has been previewed.
 const pending=[...new Set(context.rows.map(r=>r.p))].map(prepareTypography).filter(Boolean)
 const layers=prepareLayers(context.rows.map(r=>r.p))
 if(layers)pending.push(layers)
 context.loading=pending.length>0
 if(layers){
  el.querySelector('.output-info').textContent='正在载入题面…'
  for(const b of el.querySelectorAll('.modfoot .output-pdf,.modfoot .output-print'))b.disabled=true
 }else drawMixed(el)
 if(context.loading){
  return Promise.all(pending).then(()=>{
   if(!el.isConnected)return
   context.loading=false
   drawMixed(el)
  }).catch(e=>{if(el.isConnected)showError(e)})
 }
}
function drawMixed(el,index){
 const ctx=livePreviews.get(el),{rows,p,single}=ctx
 ctx.plan=composePlan(rows,p)
 const body=el.querySelector('.mix-paper'),sidebar=el.querySelector('.mix-side')
 const pos=sidebar.querySelector('.mix-list')?.scrollTop||0
 const before=body.scrollTop
 const notice=body.querySelector('.practice-warning')
 if(single&&notice)notice.hidden=ctx.only
 el.querySelector('.mix-head').innerHTML=mixTools(rows)+(single?`<label><input type="checkbox" class="mix-only" ${ctx.only?'checked':''}>仅已确认</label>`:'')
 sidebar.innerHTML=mixSidebar(rows)
 sidebar.querySelector('.mix-list').scrollTop=pos
 const paper=el.querySelector('.print-preview')
 paper.innerHTML=printMarkup(ctx.plan.boxes,ctx.plan.options)
 const pages=paper.querySelectorAll('.sheet-page').length
 el.querySelector('.output-info').textContent=(single?'本页 · ':'')+'共 '+rows.length+' 题 · A4 '+pages+' 页'
 if(ctx.loading)el.querySelector('.output-info').textContent='正在匹配原卷排版…'
 for(const b of el.querySelectorAll('.modfoot .output-pdf,.modfoot .output-print'))b.disabled=!rows.length||!!ctx.loading
 body.scrollTop=before
 if(index!=null)locateMix(el,index)
}
function locateMix(el,index){
 const paper=el.querySelector('.mix-paper')
 const node=paper.querySelectorAll('.sheet-figure')[index]
 if(!node)return
 // In WebKit the clipped SVG's bounds can include the full underlying scan.
 const frame=paper.getBoundingClientRect(),matrix=node.parentNode.getScreenCTM()
 if(matrix){
  const top=matrix.f,height=(node.y.baseVal.value+node.height.baseVal.value)*matrix.d
  if(top<frame.top+6||top+height>frame.bottom-6)paper.scrollTop+=top-frame.top-Math.max(8,(frame.height-height)/2)
 }
 el.querySelectorAll('.mix-item').forEach((n,i)=>n.classList.toggle('selected',i===index))
}
function previewOutput(pdf){
 const preview=livePreviews.get($('.mixed-preview'))
 if(preview?.plan&&!preview.loading)return outputPlan(preview.plan,pdf)
}
function changeMix(rows,mode,index){
 $('#toast').classList.remove('on')
 for(const [i,row] of rows.entries()){
  if(index!=null&&index!==i)continue
  row.mode=mode==='original'&&row.original?'original':'ai'
  if(row.original&&row.choices){
   if(row.mode===(selectedTeacher(row.p)?'original':'ai'))row.choices.delete(row.id)
   else row.choices.set(row.id,row.mode)
  }
 }
}
document.addEventListener('click',event=>{
 const button=event.target.closest('button[data-mode],.mix-locate')
 if(!button||busy||button.disabled)return
 const row=button.closest('[data-mix-index]'),index=row?Number(row.dataset.mixIndex):null
 const el=button.closest('.mixed-preview')
 if(button.classList.contains('mix-locate'))return locateMix(el,index)
 const mode=button.dataset.mode
 if(el){
  const ctx=livePreviews.get(el)
  changeMix(ctx.rows,mode,index)
  drawMixed(el,index)
  updateScopeLabels()
 }else if(button.closest('.quiz-layout')){
  if(!button.closest('.loading-sources'))switchQuizSource(mode,index,!!button.closest('.quiz-inline'))
  return
 }else return
 const group=index===null?'.mix-global':'[data-mix-index="'+index+'"]'
 el.querySelector(group+' [data-mode="'+mode+'"]')?.focus({preventScroll:true})
})
document.addEventListener('change',event=>{
 if(!event.target.matches('.mix-only'))return
 const el=event.target.closest('.mixed-preview'),ctx=livePreviews.get(el)
 ctx.only=event.target.checked
 ctx.rows=mixRows(ctx.boxes.filter(b=>!ctx.only||b.ok),ctx.choices)
 drawMixed(el)
})

let quizRows=[],quizPlan
function refreshQuizSources(){
 const root=$('.quiz-layout')
 const job=prepareSources(quizRows.map(row=>row.p))
 if(!job)return
 root.classList.add('loading-sources')
 $('#count').textContent='正在读取本机原题…'
 $('#pdfExport').disabled=$('#print').disabled=true
 job.then(()=>{
  if(!root.isConnected)return
  root.classList.remove('loading-sources')
  refreshQuiz()
 }).catch(e=>{
  if(!root.isConnected)return
  root.classList.remove('loading-sources')
  refreshQuiz()
  toast(e.message)
 })
}
function makeQuizPlan(){
 quizRows=mixRows(quiz.keys.map(get).filter(Boolean),quizChoices())
 quizPlan=composePlan(quizRows,null,{...quiz,quizSheet:true})
 return printMarkup(quizPlan.boxes,quizPlan.options)
}
