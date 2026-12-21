// Acknowledgements are independent of grading and of the selected print
// source. Keep the recognizer's doubt intact for later edits and rechecks.
function reviewReason(row){
 return row.mode==='ai'?row.warning||'':row.note||''
}
function reviewedIds(p,b){
 const parts=selectedParts(p,b)
 if(parts.length)return parts.map(q=>q.id)
 if(b.id)return [b.id]
 // A manual selection without an ID prints the whole corrected layer
 // through a clip. Track edits to questions inside that selection.
 return p.questions.filter(q=>q.x<b.x+b.w&&q.x+q.w>b.x&&q.y<b.y+b.h&&q.y+q.h>b.y).map(q=>q.id)
}
function reviewContent(p,b,mode,ids=reviewedIds(p,b)){
 if(mode!=='ai')return ['v2',null]
 const content=ids.map(id=>[id,p.questions.find(q=>q.id===id)?.reviewDigest||p.blankDigest])
 return ['v2',content.length?content:p.blankDigest]
}
// 1.15.2 stored a file-cache key in slot zero, along with the real body,
// source, region, warning and corrections. Retain those checks on import.
// As with studyId, migrate in memory only until the user's next normal save.
function upgradePrintReviews(p,entry){
 if(!entry.printReviews)return
 for(const b of entry.boxes){
  const reviews=entry.printReviews[b.studyId]
  if(!reviews)continue
  for(const mode of ['ai','original']){
   if(!reviews[mode])continue
   let old
   try{old=JSON.parse(reviews[mode])}catch{continue}
   if(!Array.isArray(old)||old.length!==10||typeof old[0]!=='string'||!/^[a-f0-9]{64}$/.test(old[0])||
      old[1]!==p.body||old[7]!==mode||old[4]!== (b.id??null))continue
   old[0]=reviewContent(p,b,mode)
   reviews[mode]=JSON.stringify(old)
  }
 }
}
function reviewStamp(row){
 const {p,b,original,ai,mode}=row
 const region=item=>item&&[item.x,item.y,item.w,item.h,item.poly,item.printTrim]
 const ids=reviewedIds(p,b)
 return JSON.stringify([reviewContent(p,b,mode,ids),p.body,p.teacher?.version,p.teacher?.alignedSha,
  b.id,region(b),region(original),mode,reviewReason(row),
  mode==='ai'&&[region(ai),!!p.typeset,ids.map(id=>data.corrections[p.id+':'+id]?.lines)]])
}
function reviewConfirmed(row){
 const stamp=state(row.p)?.printReviews?.[row.b.studyId]?.[row.mode]
 return !!(stamp&&reviewReason(row)&&stamp===reviewStamp(row))
}
function reviewButton(row,i){
 const checked=!printBlocker(row)&&reviewConfirmed(row)
 return `<button type="button" class="review-link${checked?' reviewed':''}" data-do="reviewQuiz:${i}"
  aria-label="第 ${i+1} 题 · ${checked?'重新核对':'核对题面'}" title="${esc(reviewReason(row))}">
  ${checked?icon('tick',13)+'已核对':'核对题面'+icon('next',12)}</button>`
}
function quizReviewMessage(row,i){
 const reason=printBlocker(row)||reviewReason(row)
 if(!reason)return ''
 const short=reason.includes('未能确认图中')?'配图信息待确认':
  reason.includes('可能需要配图')?'请检查配图是否完整':
  reason.includes('对话')?'请检查人物和数据':
  reason.includes('共用')?'请检查共用图表或题干':
  reason.includes('手动选区')?'请检查手动选区':
  reason.includes('缺少内容')?'请检查题面是否完整':reason
 return (mixNote(row)?`<small class="mix-note" title="${esc(reason)}">${esc(short)}</small>`:'')+reviewButton(row,i)
}
function reviewCrop(item){
 return crop({...item,...item.printTrim},true,false,item.printLayer)
}
function reviewQuiz(i,flow=null){
 const row=flow?.row||quizRows[i]
 if(!row||!flow&&!$('.quiz-layout'))return
 if(!flow&&$('.quiz-layout.loading-sources'))return toast('正在读取本机题面，请稍后核对')
 const blocked=printBlocker(row),reason=blocked||reviewReason(row)
 if(!reason)return
 const {b,p,mode,original,ai}=row
 const checked=!blocked&&reviewConfirmed(row),stamp=reviewStamp(row)
 const isAI=mode==='ai',compareOriginal=isAI&&!!original
 const chosen=isAI?ai:original
 const title=isAI?'AI 整理':'原卷原题'
 const reference=compareOriginal?'原卷原题':'批改卷扫描图'
 const action=original?btn('useOther',isAI?'改用原题':'改用 AI 整理','','soft'):''
 const extra=compareOriginal?btn('toggleScan','查看扫描图','','link'):''
 const confirm=checked?'重新提醒':flow?.total>1?'确认并核对下一题':'确认无误'
 const navigation=flow?`<div class="review-nav">${btn('prevReview','上一题','','link',flow.pos?'':'disabled')}
  待核对 ${flow.pos+1} / ${flow.total}${btn('nextReview','下一题','','link',flow.pos+1<flow.total?'':'disabled')}</div>`:''
 const detail=isAI&&reason.includes('未能确认图中')&&findQ(b.id,p.id)?.doubt
 const advice=compareOriginal?'请比对文字、数字和配图。如有不一致，可直接改用原题。':'请对照扫描图检查文字、数字、图表和截取范围。'
 const where=[p.title,'第 '+p.part+' 页',b.id?'原第 '+b.id+' 题':'手动选区'].map(esc).join(' · ')
 const show=item=>`${item.instruction?'<p>'+esc(item.instruction)+'</p>':''}${reviewCrop(item)}`
 modal('核对题面 · 第 '+(i+1)+' 题',`
  <div class="review-location splitrow"><span>${where}</span>${navigation}</div>
  <div class="review-reason${checked?' reviewed':''}">${icon(checked?'tick':'info',17)}
   <div><strong>${checked?'已核对当前题面':esc(detail||reason)}</strong>
   <span>${blocked?'修复后才能继续打印或导出。':checked?'如需再次检查，点「重新提醒」可恢复本题提示。':advice}</span></div></div>
  <div class="review-pair">
   <section><header><b id="reviewLabel">${reference}</b>${extra}</header>
    <div id="reviewReference">${compareOriginal?show(original):crop(b)}</div></section>
   <section><header><b>${title}</b>${tag('当前打印题面','purple')}</header>
    <div id="reviewChosen">${blocked?esc(blocked):show(chosen)}</div></section>
  </div>
  <p class="helper">确认只对本题当前版本生效。题面或选区变化后会重新提醒。核对提示不会印在练习卷上。</p>`,
  btn('expandReview','放大查看','','link')+btn(flow?'reviewBack':'close','返回')+action+
  (blocked?'':btn('confirmReview',confirm,checked?'reset':'tick','primary')),'quiz-review')
 const dialog=$('.quiz-review')
 const checkCurrent=()=>dialog.isConnected&&(flow?flow.current():quizRows[i]===row)&&row.mode===mode&&reviewStamp(row)===stamp
 if(flow){
  dialog.querySelector('[data-do="reviewBack"]').onclick=()=>{if(!busy)flow.back()}
  for(const [name,step] of [['prevReview',-1],['nextReview',1]]){
   dialog.querySelector('[data-do="'+name+'"]').onclick=()=>{if(!busy&&checkCurrent())flow.step(step)}
  }
 }
 const expand=dialog.querySelector('[data-do="expandReview"]')
 expand.onclick=()=>{
  const pair=dialog.querySelector('.review-pair')
  const large=pair.classList.toggle('stacked')
  expand.textContent=large?'并排对照':'放大查看'
  pair.scrollIntoView({block:'start'})
 }
 const toggle=dialog.querySelector('[data-do="toggleScan"]')
 let scan=false
 if(toggle)toggle.onclick=()=>{
  scan=!scan
  $('#reviewLabel').textContent=scan?'批改卷扫描图':reference
  $('#reviewReference').innerHTML=scan?crop(b):show(original)
  toggle.textContent=scan?'查看原题':'查看扫描图'
 }
 const use=dialog.querySelector('[data-do="useOther"]')
 if(use)use.onclick=()=>{
  if(busy)return
  if(!checkCurrent())return toast('题面已变化，请重新核对')
  if(flow)return flow.done(isAI?'original':'ai')
  closeDialog()
  switchQuizSource(isAI?'original':'ai',i)
  toast('本次组卷已改用'+(isAI?'原题':'AI 整理'))
 }
 if(blocked)return
 const confirmButton=dialog.querySelector('[data-do="confirmReview"]')
 confirmButton.onclick=async()=>{
  if(busy||confirmButton.disabled)return
  if(!checkCurrent()||!b.studyId)return toast('题面已变化，请重新核对')
  busy=true
  confirmButton.disabled=true
  try{
   const reviews=state(p).printReviews??={}
   const entry=reviews[b.studyId]??={}
   if(checked){
    delete entry[mode]
    if(!Object.keys(entry).length)delete reviews[b.studyId]
    if(!Object.keys(reviews).length)delete state(p).printReviews
   }else entry[mode]=stamp
   save(checked?'review/'+p.id+'/'+b.studyId+'/'+mode:null)
   await flush()
   if(flow){
    if(dialog.isConnected)flow.done()
    return
   }
   if(dialog.isConnected)closeDialog()
   refreshQuiz()
   toast(checked?'已恢复本题提示':'已核对本题，题面变化后会重新提醒')
  }catch(e){showError(e)}
  finally{busy=false;confirmButton.disabled=false}
 }
}
