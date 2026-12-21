// The review action can reuse the automatic comparison without another request.
const originalRuns=new Map()
const matchApprovals=new WeakMap()
function failedMatch(p){
 const entry=printMatches.get(p.id)
 return !!(autoReport(p)?.failed||(entry?.failed&&entry.stamp===printStamp(p)))
}
// A manual crop, an unpaired page or one uncertain question is not a failed job.
function refreshProofRetry(p){
 const slot=$('.proof-retry')
 if(!slot||p!==current)return
 const failed=p.teacher&&failedMatch(p)&&draft(p).length&&!availableReview(p)
 if(!failed)slot.replaceChildren()
 else if(!slot.firstChild)slot.innerHTML=btn('retryMatch:'+p.id,'重新匹配原题','reset','retry-match','aria-label="重新匹配原题" title="重新匹配本页原题，发送前需确认"')
}
function comparable(pages){
 return pages.filter(p=>p.questions&&p.teacher&&draft(p).length)
}
function availableReview(p){
 const existing=currentPrintMatch(p)
 if(existing)return existing
 const adopted=state(p)?.originalRun
 if(adopted?.version!==p.teacher.version)return null
 const list=draft(p)
 return list.length===adopted.items.length&&list.every((b,i)=>!b.poly&&sameRegion(adopted.items[i],b))?adopted:null
}
function matchAction(list){
 const missing=list.filter(p=>!availableReview(p))
 if(!missing.length)return icon('eye')+'查看匹配结果'
 return missing.some(failedMatch)?icon('reset')+'重新匹配原题':icon('spark')+'AI 匹配原题'
}
function matchButton(pages,style=''){
 const list=comparable(pages)
 if(!list.length)return ''
 return btn('sourceAI:'+list[0].id,matchAction(list),'',style)
}
// Resolve saved manual results on demand without replacing the focused button.
async function syncMatchMenu(menu){
 const button=menu.querySelector('[data-do^="sourceAI:"]')
 if(!button)return
 const list=comparable(examPages(findPage(button.dataset.do.split(':')[1])))
 if(!list.length)return
 const showState=()=>{button.innerHTML=matchAction(list)}
 showState()
 const pending=prepareSources(list.filter(q=>!availableReview(q)))
 if(!pending)return
 const loading=setTimeout(()=>{
  if(button.isConnected&&!menu.hidden)button.innerHTML=icon('clock')+'读取匹配记录…'
 },120)
 try{
  await pending
 }catch{
  // The click handler checks the cache again before offering a cloud request.
 }finally{
  clearTimeout(loading)
  if(button.isConnected&&list.every(q=>findPage(q.id)===q))showState()
 }
}
function validReview(result){
 return result?.pages?.length&&result.pages.every(page=>{
  const p=findPage(page.id)
  if(!p?.teacher||p.teacher.version!==page.version||!p.questions)return false
  const boxes=draft(p)
  return boxes.length===page.items.length&&page.items.every((item,i)=>item.key===boxes[i].key&&item.pid===p.id)
 })
}
function matchParams(id,list){
 const pages=list.map(q=>({
  id:q.id,version:q.teacher.version,body:q.body,alignedSha:q.teacher.alignedSha,keys:draft(q).map(b=>b.key),
  retry:printMatches.get(q.id)?.retry
 }))
 return {id,pages,rev}
}
async function askSourceAI(id,pageOnly=false){
 const p=findPage(id),pages=pageOnly?[p]:examPages(p),all=comparable(pages)
 if(!all.length)return toast('请先添加原卷，完成识别并选好错题。')
 let list=all.filter(q=>!availableReview(q))
 busy=true
 try{
  if(list.length){
   await prepareSources(list)
   list=all.filter(q=>!availableReview(q))
  }
  if(!list.length)return showSourceReport({id,pages:all.map(availableReview)})
 }finally{busy=false}
 const count=list.reduce((n,q)=>n+draft(q).length,0)
 const skip=pages.filter(q=>q.questions&&!q.teacher&&draft(q).length)
 const uncertain=list.some(q=>!q.teacher.reliable)
 modal(list.some(failedMatch)?'重新匹配原题':'AI 匹配原题',`<h4>${esc(pageOnly?pageName(p):p.title)}</h4>
 ${all.length>list.length?`<p>已复用 ${all.length-list.length} 页本机结果，仅发送下方页面。</p>`:''}
 <p>已选 <b>${count} 道题</b>，分布在 ${list.length} 页。模型将查找对应的原题、插图和表格，结果可先预览再采用。</p>
 <div class="ai-pages">${list.map(q=>`<div><img alt="原版第 ${q.part} 页正文" src="${fileURL(q,'aligned.png')}"><strong>第 ${q.part} 页 · ${draft(q).length} 题</strong></div>`).join('')}</div>
 ${skip.length?`<p>第 ${skip.map(q=>q.part).join('、')} 页还没有原版试卷，本次跳过。</p>`:''}
 ${uncertain?'<div class="notice caution">部分页面对齐可信度较低，请先检查对应关系。</div>':''}
 <div class="notice">${icon('info',17)}<span>仅发送上方原版正文图片、已识别的印刷文字和选区位置给 DeepSeek。不会发送整份文件、手写扫描图、笔记或答案。按 API 用量计费。</span></div>
 ${retryConsent(list.filter(q=>printMatches.get(q.id)?.retry),'retryMatchConsent')}
 <label class="agree"><input type="checkbox" id="approveMatch">已核对发送范围，不含姓名、班级等个人信息</label>`,
 btn('close','取消')+btn('runMatch:'+id,'开始云端匹配','spark','primary','id="runMatch" disabled'),'ai-match')
 // Bind the exact displayed pages and selections to this dialog. A retry must
 // never expand to the whole exam when the user confirms or resumes the job.
 matchApprovals.set($('#runMatch'),{all,list,stamps:all.map(printStamp)})
 for(const field of [$('#approveMatch'),$('#retryMatchConsent')])if(field)field.onchange=()=>$('#runMatch').disabled=!$('#approveMatch').checked||$('#retryMatchConsent')?.checked===false
}
async function runSourceMatch(id,resume=null){
 const button=$('#runMatch'),approval=matchApprovals.get(button)
 if(busy||(!resume&&(!approval||!$('#approveMatch')?.checked||$('#retryMatchConsent')?.checked===false||button.dataset.do!=='runMatch:'+id)))return
 busy=true
 try{
  // Persist the current selections and bind the request to the saved revision.
  if(!resume)save()
  await flush()
  if(!resume&&(!button.isConnected||!approval.all.every((p,i)=>findPage(p.id)===p&&printStamp(p)===approval.stamps[i])))
   throw Error('选框或原版已更改，请重新核对发送范围。')
  closeDialog()
  progress('正在核对本机选区…',{kind:'matchPDF'})
  const {job}=resume||await request('matchPDF',matchParams(id,approval.list))
  let result
  try{
   result=await watchJob('matchPDF',job)
  }catch(error){
   // A later page may have failed after earlier pages were saved to disk.
   if(!error.checkProgress){
    const targets=approval?.list||comparable(catalog)
    for(const q of targets)if(!availableReview(q))printMatches.delete(q.id)
    if(approval){
     try{await prepareSources(targets)}catch{ /* Keep the original error. */ }
     updateScopeLabels()
    }
   }
   throw error
  }
  if(!validReview(result))throw Error('试卷或题目已发生变化，请重新打开匹配。')
  if(approval&&approval.all.length>approval.list.length){
   const fresh=new Map(result.pages.map(q=>[q.id,q]))
   const combined=approval.all.map(q=>fresh.get(q.id)||availableReview(q))
   if(combined.every(Boolean))result={...result,pages:combined}
  }
  showSourceReport(result)
 }finally{
  finishProgress()
  busy=false
 }
}
function showSourceReport(result){
 if(!validReview(result))return toast('页面已变更，请重新匹配。')
 const p=findPage(result.id),items=result.pages.flatMap(q=>q.items)
 originalRuns.set(p.group,result)
 const ok=items.filter(q=>q.matched)
 const total=result.pages.reduce((n,q)=>n+(Number(q.usage?.total_tokens)||0),0)
 const models=[...new Set(result.pages.map(q=>q.model))].map(esc).join('、')
 const applied=result.pages.every(q=>state(findPage(q.id)).originalRun?.version===q.version&&selectedTeacher(findPage(q.id)))
 const cards=items.map((q,i)=>`<article class="original-card">
 <div class="pair-heading">${tag('第 '+q.part+' 页','purple')}<strong>${i+1}. ${esc(q.title)}</strong><div class="grow"></div>${q.matched?tag('已定位','green'):tag('需核对','orange')}</div>
 ${q.instruction?`<p>${esc(q.instruction)}</p>`:''}
 ${q.matched?`<div class="original-figure">${crop(q,true,false,'teacherSheet'+q.pid)}</div>`:''}
 <small>${esc(q.note)}</small></article>`).join('')
 const complete=ok.length===items.length
 cachePrintMatches(result)
 const menu=moreActions(btn('toggleReport','查看匹配详情','info')+
  (applied?btn('undoSource:'+p.id,'还原匹配前选框','reset'):
    btn('applySource:'+p.id,'采用 '+ok.length+' 道原题','tick','',ok.length&&complete?'':'disabled')))
 const details=`<div class="report-details" hidden>
 <div class="splitrow source-result"><h4>已定位 ${ok.length} / ${items.length} 道原题</h4><small>${models} · ${total.toLocaleString()} tokens</small></div>
 <p>${applied?'已将原题用于重练。':'打印选项仅影响输出。要更改错题本中的题面，请在「更多操作」中采用原题。'}</p>
 <div class="original-grid">${cards}</div></div>`
 const boxes=examPages(p).flatMap(q=>(result.pages.some(r=>r.id===q.id)?draft(q):confirmedFor(q)).map(b=>({...b,pid:q.id})))
 const notice=boxes.some(b=>!b.ok)?'<p class="practice-warning">本次匹配包含尚未确认的选题，请核对后打印。</p>':''
 const pending=openMixedPreview(p,boxes,{tools:menu,notice,details,actions:outputButtons('exportSource:'+p.id,'printSource:'+p.id)})
 updateScopeLabels()
 return pending
}
async function sourceDecision(action,id){
 const p=findPage(id),result=originalRuns.get(p.group)
 if(!validReview(result))return toast('选区已改变，请重新匹配。')
 if(action==='exportSource'||action==='printSource')return previewOutput(action==='exportSource')
 const undo=action==='undoSource'
 if(!undo&&result.pages.some(q=>q.items.some(item=>!item.matched)))return
 const before=clone(data.pages)
 try{
  for(const page of result.pages){
   const q=findPage(page.id),st=state(q),list=draft(q)
   if(undo){
    const saved=st.originalBackup
    if(!saved||saved.version!==q.teacher.version||!list.every((b,i)=>['x','y','w','h'].every(k=>b[k]===page.items[i][k])))
     throw Error('已有新的手动调整，已保留当前选框。')
    list.forEach((b,i)=>Object.assign(b,saved.rects[i]))
    st.teacher=saved.teacher
    if(saved.aiVersion)st.aiVersion=saved.aiVersion
    else delete st.aiVersion
    delete st.originalBackup
    delete st.originalRun
   }else{
    if(!st.originalBackup||st.originalBackup.version!==q.teacher.version)
     st.originalBackup={teacher:st.teacher||null,aiVersion:st.aiVersion,version:q.teacher.version,rects:list.map(({x,y,w,h})=>({x,y,w,h}))}
    list.forEach((b,i)=>{const {x,y,w,h}=page.items[i]; Object.assign(b,{x,y,w,h})})
    st.teacher=q.teacher.version
    delete st.aiVersion
    st.originalRun=page
   }
  }
 }catch(e){data.pages=before;invalidateSelections();throw e}
 // Roll back only an invalid local transformation, never a submitted save.
 invalidateSelections()
 quiz=study=null
 const target=result.pages.some(q=>q.id===current?.id)?current:p
 busy=true
 try{
  save()
  await flush()
 }catch(e){
  if(route==='spark'&&current===target)openComparisonAfterUpdate(target)
  throw e
 }finally{busy=false}
 openComparisonAfterUpdate(target)
 toast(undo?'已还原原有选框和题面':'已采用 '+result.pages.reduce((n,q)=>n+q.items.length,0)+' 道原版题目，可随时返回核对')
}
function openComparisonAfterUpdate(p){
 openEditor(p.id,true)
}
function handleOriginalReview(action,id){
 switch(action){
  case 'sourceAI':return askSourceAI(id)
  case 'retryMatch':return askSourceAI(id,true)
  case 'runMatch':return runSourceMatch(id)
  case 'toggleReport':{
   const details=$('.source-report .report-details')
   details.hidden=!details.hidden
   $('.source-report .mix-work').hidden=!details.hidden
   $('.source-report .modbody').scrollTop=0
   $('[data-do="toggleReport"]').innerHTML=icon(details.hidden?'info':'eye')+(details.hidden?'查看匹配详情':'返回打印预览')
   break
  }
  case 'applySource':case 'undoSource':case 'printSource':case 'exportSource':return sourceDecision(action,id)
  default:return handleExam(action,id)
 }
}
