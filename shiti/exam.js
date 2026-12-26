// Exam order is independent of the order in which scans reached the library.
const examGroups=()=>pageIndex().exams
const examPages=p=>pageIndex().byGroup.get(p?.group)||[]
const inExam=()=>route==='papers'&&focus?.exam
const examCount=pages=>pages.reduce((n,p)=>n+(state(p)?.boxes?.length||0),0)
const examPending=pages=>pages.filter(p=>!p.questions)
const examReview=pages=>pages.filter(p=>p.questions&&state(p)?.draft!=null)
function pageBadge(p){
 if(!p.questions)return p.body?tag('待识别','orange'):tag('待裁切','orange')
 if(state(p).draft!=null)return tag('待校对','purple')
 return tag('已校对','green')
}
function examThumb(p){
 return `<img loading="lazy" alt="" src="${fileURL(p,p.body?'preview.jpg':'original.jpg')}">`
}
// Keep manual choices when filtering or returning from a page. A new scan starts a fresh list.
const expandedExams=new Set()
let latestScanId
function syncExamExpansion(){
 const latest=catalog[0]
 if(latestScanId===latest?.id)return
 latestScanId=latest?.id
 expandedExams.clear()
 if(latest)expandedExams.add(latest.group)
}
function examFilm(pages){
 const p=pages[0],single=pages.length===1
 const tiles=pages.map(q=>{
  const label=(q.questions?'校对':q.body?'检查':'裁切')+'第 '+q.part+' 页'
  return `<button type="button" class="film-item" data-do="openPage:${q.id}" aria-label="${label}" title="${label}"><span class="film-img">${examThumb(q)}</span><span class="splitrow"><strong>第 ${q.part} 页</strong>${pageBadge(q)}</span></button>`
 }).join('')
 if(!single)return tiles
 return tiles+`<p class="film-details">${esc(p.source)} · ${p.ocr??0} 个 OCR 区域${p.questions?`<br>${p.total} 题 · AI 预选 ${p.selected} 道 · 已收录 ${state(p).boxes.length} 道`:''}</p>`
}
function examCard(pages){
 const p=pages[0],total=pages.length,waiting=examPending(pages).length,review=examReview(pages).length
 const status=waiting?waiting+' 页待识别':review?review+' 页待校对':'已校对'
 const badges=total===1?singlePaperBadges(p):tag(status,waiting?'orange':review?'purple':'green')
 const open=expandedExams.has(p.group)
 return `<article class="exam-card" data-exam="${p.id}">
  <div class="splitrow exam-head"><div class="exam-info"><div class="row">
   <h3><button type="button" class="exam-toggle" data-do="toggleExam:${p.id}" aria-expanded="${open}" aria-controls="pages-${p.id}" title="${open?'收起试卷':'展开试卷'}">${icon('next',16)}${tag(p.subject,'purple')}<span>${esc(p.title)}</span></button></h3>${badges}</div>
   <p>${p.date.replaceAll('-','.')}　·　${p.size==='A3'?'A3 对折':'A4'}　·　共 ${total} 页　·　已识别 ${total-waiting} 页</p></div>
   <div class="row paper-output">${cardActions(pages)}</div></div>
  <div class="exam-film" id="pages-${p.id}" ${open?'':'hidden'}>${open?examFilm(pages):''}</div>
 </article>`
}
function toggleExam(p){
 if(!p)return
 const film=document.getElementById('pages-'+p.id)
 if(!film)return
 const button=film.closest('.exam-card').querySelector('.exam-toggle')
 const open=film.hidden
 if(open)expandedExams.add(p.group)
 else expandedExams.delete(p.group)
 button.setAttribute('aria-expanded',String(open))
 button.title=open?'收起试卷':'展开试卷'
 film.innerHTML=open?examFilm(examPages(p)):''
 film.hidden=!open
}
// A specific thumbnail or page number always addresses its own scan, even
// when another page in this exam still needs recognition or confirmation.
async function openPaperPage(p){
 if(!p||busy)return
 if(route==='spark'&&current===p)return
 const frame=$('#editor')
 if(frame&&(dirty||saving)){
  const previous=current
  busy=true
  frame.inert=true
  try{await flush()}
  finally{frame.inert=false;busy=false}
  if(!frame.isConnected||current!==previous)return
 }
 openEditor(p.id,true)
}
function pageSwitcher(p,pages,action='openPage'){
 if(pages.length<2)return ''
 const i=pages.indexOf(p)
 const turn=(q,label,ic)=>btn(q?action+':'+q.id:'noop','',ic,'page-turn',`title="${label}" aria-label="${label}" ${q?'':'disabled'}`)
 const numbers=pages.map(q=>{
  const title='第 '+q.part+' 页'
  return btn(action+':'+q.id,String(q.part),'','page-number',`aria-label="${title}" title="${title}" ${q===p?'aria-current="page"':''}`)
 }).join('')
 return `<nav class="page-picker" aria-label="试卷翻页">${turn(pages[i-1],'上一页','back')}<div class="page-numbers">${numbers}</div>${turn(pages[i+1],'下一页','next')}</nav>`
}
function revealPageNumber(root){
 const active=root.querySelector('.page-number[aria-current="page"]')
 if(!active)return
 const strip=active.parentElement
 strip.scrollLeft=active.offsetLeft-(strip.clientWidth-active.offsetWidth)/2
}
function examHeading(p,pages){
 const title=esc(p.title)
 return btn('go:papers','<span>试卷管理</span>','back','link exam-back','aria-label="返回试卷管理" title="返回试卷管理"')+
  `<h2 class="exam-name" title="${title} · 共 ${pages.length} 页">${title}</h2>`
}
function pageNavigation(p,pages){
 return btn('go:papers','试卷管理','back','link')+pageSwitcher(p,pages)
}
// The viewer and the batch check share a page selection independent of the editor.
function openExam(p,{view='识别正文',batch=false}={}){
 if(!p)return go('papers')
 current=p
 go('papers',{exam:p.group,page:p.id,view,batch})
}
function examSheet(p,pages,pending,checking){
 const views=pending?['识别正文','扫描原卷']:['识别正文','扫描原卷','空白卷']
 const view=views.includes(focus.view)?focus.view:views[0]
 const image=view==='扫描原卷'||!p.body?'original.jpg':'preview.jpg'
 const aspect=image==='preview.jpg'&&p.shape?p.shape.join(' / '):[90,270].includes(p.angle)?'297 / 210':'210 / 297'
 const details=p.questions?`已收录 ${state(p).boxes.length} 道`:p.body?`OCR ${p.ocr??0} 个区域`:'请先裁切正文'
 const heading=checking?'<h3>检查整卷</h3>':examHeading(pages[0],pages)
 return `<section class="exam-sheet" data-page="${p.id}">
 <div class="splitrow exam-toolbar${checking?'':' exam-viewbar'}">
 <div class="row">${heading}${pageSwitcher(p,pages,'examPage')}${pageBadge(p)}<small>${details}</small></div>
 <div class="row">${tabs(views,view,'examView')}
 ${btn('openPage:'+p.id,p.questions?'校对本页':p.body?'单页处理':'裁切本页',p.questions?'pencil':'scan','soft')}</div>
 </div>
 <div class="exam-stream" tabindex="0" aria-label="第 ${p.part} 页${view}">
 ${p.warning?`<p class="notice caution">${esc(p.warning)}</p>`:''}
 ${view==='空白卷'?entire(p,true):`<img src="${fileURL(p,image)}" style="aspect-ratio:${aspect}" alt="第 ${p.part} 页${image==='original.jpg'?'原稿':'正文'}">`}
 </div></section>`
}
function examWorkspace(pages){
 const p=pages[0],selected=findPage(focus.page)||p,left=examPending(pages)
 // Viewing scans stays separate from batch processing, even on an unfinished paper.
 const checking=focus.batch&&left.length>0
 let header='',summary=''
 if(checking){
  const missing=left.find(q=>!q.body),plan=examPlan(p)
  const action=missing?btn('correct:'+missing.id,'裁切第 '+missing.part+' 页','scan','primary'):
   btn('confirmExam:'+p.id,(left.length===pages.length?'整卷识别':'继续识别')+' · '+left.length+' 页','spark','primary')
  const hint=missing?'请先裁切未定位的页面。':'请逐页检查正文，确保题目完整且不含姓名、班级等个人信息。'
  header=`<div class="splitrow exam-title"><div class="row">${btn('go:papers','试卷管理','back','link')}<h2>${esc(p.title)}</h2>${tag('共 '+pages.length+' 页','purple')}</div>
   <div class="row">${plan.boxes.length?previewLink(p,plan)+examOutputs(p,plan):btn('again:'+p.id,'续扫一页','plus')}${examTools(pages,{focus:selected,continuing:!plan.boxes.length})}</div></div>`
  summary=`<div class="splitrow exam-summary"><p>${hint}</p>${action}</div>`
 }
 return `<section class="exam-work">${header}
 <section class="panel exam-preview">${examSheet(selected,pages,left.length,checking)}${summary}</section></section>`
}
function canReviewExam(p){
 return p&&(inExam()===p.group||(route==='scan'&&scanPage===p))
}
function confirmExam(id,pageOnly=false){
 const page=findPage(id)
 if(!canReviewExam(page)||(pageOnly&&route!=='scan'))return
 const pages=pageOnly?[page]:examPages(page),pending=examPending(pages)
 if(!pending.length)return
 const missing=pending.find(p=>!p.body)
 if(missing){
  resumePage(missing)
  return cropDialog()
 }
 const stale=pending.find(p=>p.teacher?.pendingAlignment)
 if(stale)return modal('原卷待重新对齐',`<p>第 ${stale.part} 页的正文已变化。请先重新对齐或移除本页关联，再开始识别。</p>`,sourceButton(stale),'small')
 const done=pages.length-pending.length,paired=pending.some(p=>p.teacher)
 const review=paired?`<div class="proof-grid">${pending.map(p=>`<section>
  <div class="splitrow"><strong>第 ${p.part} 页</strong>${p.teacher?(p.teacher.reliable?'':tag('核对对齐位置','orange')):tag('仅识别','purple')}</div>
  <div class="proof-pair">${proofImage(p,false)}${p.teacher?proofImage(p,true):'<small>未关联原版</small>'}</div>
 </section>`).join('')}</div>`:
  `<div class="batch-proof">${pending.map(p=>`<button data-do="proofScan:${p.id}" title="放大查看第 ${p.part} 页">${examThumb(p)}<span>第 ${p.part} 页</span></button>`).join('')}</div>`
 const summary=pageOnly?`本次仅处理 <b>第 ${page.part} 页</b>，其他页保持不变。`:
  `共 ${pages.length} 页，本次识别 <b>${pending.length} 页</b>。${done?'已识别的 '+done+' 页将跳过。':''}`
 const submit=pageOnly?btn('recognize',pageRecognitionLabel(page),'spark','primary','id="startAI" disabled'):
  btn('runExam:'+id,'开始识别 '+pending.length+' 页'+(paired?'并自动匹配':''),'spark','primary','id="runExam" disabled')
 modal(pageOnly?'仅识别第 '+page.part+' 页':'确认整卷识别',
  `<h4>${esc(page.title)}</h4><p>${summary}</p>${review}<div class="proof-zoom" hidden></div>${recognitionConsent(pages,!pageOnly)}`,
  btn('close','返回检查')+submit,'exam-approval'+(paired?' paired-exam':''))
}
function examEditorBar(p){
 const pages=examPages(p)
 const plan=examPlan(p)
 return `<div class="exam-editor-bar splitrow exam-toolbar exam-viewbar">
 <div class="row">${examHeading(p,pages)}${pageSwitcher(p,pages)}
 ${!p.teacher?sourceButton(p):''}<span class="proof-retry"></span></div>
 <div class="row proof-actions">
 ${previewLink(p,plan)}
 ${examOutputs(p,plan)}</div></div>`
}
function paperExportFinished(message){
 busy=false
 if(message)toast(message)
}
function handleExam(action,id){
 const p=findPage(id)
 switch(action){
  case 'toggleExam':return toggleExam(p)
  case 'openPage':return openPaperPage(p)
  case 'viewScans':return openExam(p,{view:'扫描原卷'})
  case 'exam':return openExam(p,{batch:true})
  case 'examPage':
   if(p&&inExam()===p.group&&focus.page!==id)return openExam(p,focus)
   break
  case 'examView':return openExam(findPage(focus.page),{view:id,batch:focus.batch})
  case 'confirmExam':return confirmExam(id)
  case 'confirmPage':return confirmExam(id,true)
  case 'runExam':{
   if(!canReviewExam(p)||!$('#batchAgree')?.checked||$('#runExam')?.dataset.do!=='runExam:'+p.id)return
   const pages=approvedScope(examPages(p),true)
   if(pages)return perform('recognizeGroup',{group:p.group,pages})
   break
  }
  case 'restorePicks':{
   if(route!=='spark'||!$('.restore-picks')||$('.restore-picks').dataset.page!==current.id)return
   closeDialog()
   return editorWindow()?.restorePicks?.()
  }
  case 'singlePreview':return previewPage(p)
  case 'previewExam':return practicePreview(p)
  case 'exportExam':case 'printExam':return printExam(p,action==='exportExam')
  case 'examQuiz':{
   const keys=examPages(p).flatMap(q=>confirmedFor(q).map(b=>q.id+'.'+b.key))
   if(!keys.length)return toast('请先校对并收录本卷错题')
   quiz={...sheetDefaults(),keys,title:(p.title+' · 错题重练').slice(0,28)}
   return go('quiz')
  }
  case 'paperPDF':{
   modal('导出扫描原卷',`<h4>${esc(p.title)}</h4><p>按页码合并为一份 ${examPages(p).length} 页的 A4 文件，保留卷头、手写答案和批改痕迹。文件只保存在你选择的位置。</p>`,
   btn('close','取消')+btn('savePaper:'+p.id,'选择保存位置','file','primary'),'small')
   break
  }
  case 'savePaper':
   closeDialog()
   busy=true
   if(!desktopSend('exportPaper',{ids:examPages(p).map(q=>q.id)}))paperExportFinished('请在拾题桌面版中导出整卷 PDF')
   break
 }
}

// Device percentages refer only to scanning. Other phases show the real
// stage and elapsed time; there is no duration-based estimate.
function progress(message,info={}){
 const scan=info.kind==='scan',cloudMatch=info.kind==='matchPDF',group=info.kind==='recognizeGroup',batch=group||cloudMatch
 const importPage=info.kind==='import'
 const work=scan||importPage
 const stage=info.stage||(importPage?'save':'connect')
 const part=info.part||1
 const steps=importPage?[['save','导入原件'],['ocr','本地 OCR']]:
  [['connect','连接设备'],['scan','彩色扫描'],['save','保存原件'],['ocr','本地 OCR']]
 const index=stage==='done'?steps.length:Math.max(0,steps.findIndex(([key])=>key===stage))
 const value=stage==='scan'&&Number.isFinite(info.percent)?info.percent:null
 const total=info.total||0,done=info.completed||0
 const pdf=['linkPDF','pdf'].includes(info.kind)
 let heading
 if(group){
  // A resumed job may already have finished later pages. Only part identifies the active page.
  const page=part<=total?part+'/'+total:part
  if(!total||!info.part)heading='正在识别整卷'
  else if(done===total)heading='整卷识别已完成'
  else heading=stage==='compare'?'正在匹配第 '+page+' 页原题':'正在识别第 '+page+' 页'
 }else if(scan)heading='正在扫描第 '+part+' 页'
 else if(importPage)heading='正在导入第 '+part+' 页'
 else if(cloudMatch||stage==='compare')heading='DeepSeek 正在匹配原题'
 else if(info.kind==='recognize')heading='正在识别错题'
 else heading=pdf?'正在对齐原版试卷':'正在处理试卷'
 const detail=batch&&total?(cloudMatch?'第 '+part+' 页 · ':'')+'已完成 '+done+' / '+total+' 页':
  value!==null?'扫描 '+value+'%':work?(stage==='done'?'已完成':'第 '+(index+1)+' / '+steps.length+' 步'):'处理中'
 if(!$('#working')){
  document.body.insertAdjacentHTML('beforeend',`<dialog id="working" aria-modal="true" aria-labelledby="workTitle" aria-describedby="workHint"><section class="panel work">
  <div class="row work-top"><span class="tile purple">${icon(scan?'printer':batch||info.kind==='recognize'?'spark':'papers',24)}</span><div><h3 id="workTitle"></h3>
  <p role="status"></p></div></div>
  <div class="splitrow meter-info"><strong></strong><small id="elapsed"></small></div>
  <div class="work-track" role="progressbar" aria-labelledby="workTitle"><i></i></div>
  <div class="work-stages"></div><small id="workHint"></small></section></dialog>`)
  // Make the rest of the window inert. Only the job owner may dismiss progress.
  const dialog=$('#working')
  dialog.addEventListener('cancel',e=>e.preventDefault())
  dialog.addEventListener('click',e=>e.stopPropagation())
  dialog.showModal()
 }
 const panel=$('#working'),track=panel.querySelector('.work-track')
 $('#workTitle').textContent=heading
 if(panel.querySelector('p').textContent!==message)panel.querySelector('p').textContent=message
 panel.querySelector('.meter-info strong').textContent=detail
 if(info.started||!panel.dataset.started)panel.dataset.started=info.started||Date.now()
 const elapsed=Math.max(0,Math.floor((Date.now()-Number(panel.dataset.started))/1000))
 $('#elapsed').textContent='已用时 '+pad(Math.floor(elapsed/60))+':'+pad(elapsed%60)
 const percent=work&&index===steps.length?100:batch&&total?Math.round(100*done/total):value
 track.classList.toggle('indeterminate',percent==null)
 if(percent==null)track.removeAttribute('aria-valuenow')
 else track.setAttribute('aria-valuenow',String(percent))
 track.firstElementChild.style.width=percent==null?'34%':percent+'%'
 if(panel.dataset.stage!==stage){
  panel.dataset.stage=stage
  panel.querySelector('.work-stages').innerHTML=work?steps.map(([key,label],i)=>
   `<span class="${i<index?'past':i===index?'now':''}"><b>${i<index?icon('tick',13):i+1}</b>${label}</span>`).join(''):''
 }
 $('#workHint').textContent=pdf?'只在本机匹配试卷位置。已确认的错题和选框都会保留。':batch?'逐页保存识别结果，已完成的页面会自动跳过。':scan&&index<2?'请保持试卷不动，扫描完成后再换页。':work?'正在本机处理，不会自动上传试卷。':info.kind==='recognize'?'可以最小化窗口。识别完成后会自动打开校对页。':'请等待任务完成。你可以先最小化窗口。'
}
function finishProgress(){
 const panel=$('#working')
 if(!panel)return
 panel.close()
 panel.remove()
 $('.modhead .btn')?.focus({preventScroll:true})
}
