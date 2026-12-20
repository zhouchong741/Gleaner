// Only a meaningful selection can be acknowledged. A prior acknowledgement
// must never override missing content or an invalid crop.
function printBlocker(row){
 const item=row.mode==='ai'?row.ai:row.original
 // Scope labels are built before the AI layers have been loaded. Only
 // composePlan can decide whether the actual printed prompt is empty.
 if(row.mode==='ai'&&!('ai' in row))return ''
 if(!item||item.empty)return '题面为空，请改用其他题面或返回校对。'
 const {x,y,w,h,poly}={...item,...item.printTrim}
 if(![x,y,w,h].every(Number.isFinite)||w<=0||h<=0||x< -1||y< -1||
    x+w>901||y+h>row.p.height+1||poly&&(!Array.isArray(poly)||poly.length<3||
    poly.some(pt=>!Array.isArray(pt)||pt.length!==2||pt.some(v=>!Number.isFinite(v)||v<-.001||v>1.001))))
  return '选区超出页面或范围无效，请返回校对调整选区。'
 return ''
}
function issuesFor(plan){
 return plan.rows.flatMap((row,i)=>{
  const note=mixNote(row)
  return note?[{row,i,note,blocked:!!printBlocker(row)}]:[]
 })
}
function outputPlan(plan,pdf){
 if(issuesFor(plan).length)return startReview(plan,!!pdf)
 return shitiPreparePrint(plan.boxes,plan.options,pdf)
}

// Keep the plan that was actually requested. In particular, checking a book
// or an exam must never rebuild the user's quiz or adopt its temporary choices.
function startReview(plan,pdf=null){
 const quizScope=plan===quizPlan,preview=$('.mixed-preview')
 if(quizScope&&$('.loading-sources'))return toast('正在读取本机题面，请稍后核对')
 const output=pdf!==null
 const send=pdf?'导出 PDF':'打印'
 function refresh(){
  if(quizScope){
   refreshQuiz()
   plan=quizPlan
  }else if(preview){
   drawMixed(preview)
   plan=livePreviews.get(preview).plan
  }else plan=plan.rebuild()
 }
 function showCheck(){
  const issues=issuesFor(plan),blocked=issues.some(it=>it.blocked)
  const prompt=blocked?'有题面无法输出。请改用其他题面，或返回校对后重试。':
   issues.length?'请先对照原卷。选择继续只对本次生效，不会标记为已核对。':'所有提醒都已处理，可以继续'+send+'。'
  const list=issues.map(({row,i,note,blocked})=>`<button type="button" data-review-index="${i}" class="check-item${blocked?' blocked':''}">
    <span>第 ${i+1} 题</span><div><b>${esc(row.p.title)} · 第 ${row.p.part} 页 · ${row.mode==='ai'?'AI 整理':'原题'}</b>
    <small>${esc(note)}</small></div>${icon('next',16)}</button>`).join('')
  modal((pdf?'导出前检查':'打印前检查')+(issues.length?' · '+issues.length+' 题待核对':''),
   `<p class="helper">${prompt}</p>${list}`,btn('close','返回')+
   (blocked?'':btn('continueOutput',issues.length?(pdf?'仍然导出':'仍然打印'):send,'',issues.length?'':'primary'))+
   (issues.length?btn('checkFirst','逐题核对','','primary'):''),'print-check')
  const dialog=$('.print-check')
  dialog.querySelectorAll('[data-review-index]').forEach(el=>el.onclick=()=>inspect(Number(el.dataset.reviewIndex)))
  const first=dialog.querySelector('[data-do="checkFirst"]')
  if(first)first.onclick=()=>inspect(issues[0].i)
  const proceed=dialog.querySelector('[data-do="continueOutput"]')
  if(proceed)proceed.onclick=()=>{
   if(busy||!dialog.isConnected)return
   if(issuesFor(plan).some(it=>it.blocked))return showCheck()
   closeDialog()
   return shitiPreparePrint(plan.boxes,plan.options,pdf)
  }
 }
 function inspect(index){
  const issues=issuesFor(plan)
  if(!issues.length){
   if(output)return showCheck()
   closeDialog()
   return toast('当前练习卷已没有待核对题目')
  }
  const pos=Math.max(0,issues.findIndex(it=>it.i===index)),{i,row}=issues[pos]
  const step=delta=>inspect(issues[pos+delta].i)
  reviewQuiz(i,{
   row,pos,total:issues.length,step,back:output?showCheck:closeDialog,
   current:()=>plan.rows[i]===row&&(!quizScope||plan===quizPlan),
   done:mode=>{
    if(mode)changeMix(plan.rows,mode,i)
    refresh()
    if(mode&&mixNote(plan.rows[i]))return inspect(i)
    inspect(issuesFor(plan).find(it=>it.i>i)?.i)
   }
  })
 }
 if(output)showCheck()
 else inspect()
}
