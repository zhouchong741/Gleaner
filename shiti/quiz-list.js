// Read the corrected question alone, without its printed number or the
// neighbouring instructions, answers and review notes on the page.
function quizSummary(svg,question){
 if(!question)return '手动圈选的题目，请在右侧查看题面'
 const lines=svg?Array.from(svg.querySelectorAll('text,circle')).filter(n=>!n.closest('.origNum')).map(node=>node.localName==='circle'?'○':node.textContent):[]
 return lines.join(' ').replace(/\s+/g,' ').trim()||question.instruction||'请在右侧查看题面'
}
const quizQuery=text=>text.normalize('NFKC').toLowerCase().replace(/\s+/g,'')
function quizListPanel(){
 const drawings=new Map()
 const cards=checked().map(b=>{
  const p=pageFor(b),index=p.questions.findIndex(q=>q.id===b.id),question=p.questions[index]
  if(!drawings.has(p.id))drawings.set(p.id,correctedSheet(p).querySelectorAll(':scope > svg'))
  const svgs=drawings.get(p.id),parts=selectedParts(p,b)
  const text=parts.length?parts.map(q=>partLabel(q)+' '+quizSummary(svgs[p.questions.indexOf(q)],q)).join('　'):
   quizSummary(svgs[index],question)
  const name=question?.topic||question?.title||'人工圈选'
  const number=!question?(b.poly?'自由选区':'矩形选区'):
   parts.length?'原'+partTitle(parts):
   question.numberPending||/^0-0-/.test(question.id)||question.title?.includes('题号待核对')?'题号待核对':`原第 ${question.id} 题`
  const details=[`第 ${p.part} 页`,number,status(b)]
  const search=quizQuery([p.title,p.subject,p.date,name,text,question?.instruction,...details].join(' '))
  return `<article class="quiz-pick" data-group="${esc(p.group)}" data-search="${esc(search)}">
   <label class="quiz-check"><input type="checkbox" data-key="${esc(b.key)}" aria-label="选入练习卷 · ${esc(name)} · ${esc(details.join(' · '))}"><span>${icon('tick',14)}</span></label>
   <button type="button" class="quiz-locate">
    <strong>${esc(name)}</strong><span class="quiz-summary" title="${esc(text)}">${esc(text)}</span>
    <span class="quiz-meta">${details.map(s=>`<span>${esc(s)}</span>`).join('')}</span>
   </button>
   <div class="quiz-choice"></div>
   <div class="quiz-message"></div>
  </article>`
 }).join('')
 return `<section class="panel quiz-selection" aria-label="选择题目">
  <div class="quiz-bar"><h3>选择题目</h3><span id="quizSelected" role="status"></span>${btn('toggleAll','全选','','link')}</div>
  <div class="quiz-find">
   <label class="quiz-search">${icon('search',16)}<input type="search" id="quizSearch" placeholder="搜索题目、题干或试卷" aria-label="搜索题目、题干或试卷" autocomplete="off"></label>
   <div id="quizSources"></div>
  </div>
  <div class="quiz-sidebar">
   <div class="checklist">${cards||empty('请先在校对页确认选题','go:spark')}</div>
   <div class="empty quiz-no-match" role="status" hidden>没有找到匹配的题目</div>
   ${pending().length?`<div class="notice">${icon('info',16)}待确认的题目不会加入练习卷。</div>`:''}
  </div>
 </section>`
}

// A shuffle can split one exam into several runs. Keep the actual order
// of the worksheet, including repeated local question numbers.
function groupQuizPicks(nodes){
 const titles=new Map(catalog.map(p=>[p.group,p.title]))
 const fragment=document.createDocumentFragment()
 let group
 for(const node of nodes){
  if(!group||group.dataset.group!==node.dataset.group){
   group=document.createElement('section')
   group.className='quiz-group'
   group.dataset.group=node.dataset.group
   const title=esc(titles.get(node.dataset.group))
   group.innerHTML=`<h4 class="quiz-group-head">${icon('papers',15)}<span title="${title}">${title}</span><small></small></h4>`
   fragment.append(group)
  }
  group.append(node)
 }
 $('.quiz-selection .checklist').replaceChildren(fragment)
}
function filterQuizPicks(){
 const query=quizQuery($('#quizSearch').value)
 let total=0
 for(const group of $$('.quiz-group')){
  let count=0
  for(const node of group.querySelectorAll('.quiz-pick')){
   node.hidden=!node.dataset.search.includes(query)
   if(!node.hidden)count++
  }
  group.hidden=!count
  group.querySelector('.quiz-group-head small').textContent=count+' 道'
  total+=count
 }
 $('.quiz-no-match').hidden=!!total||!$('.quiz-group')
}
function restoreQuizOrder(){
 // The underlying confirmed list follows exam, page and selection order.
 // Rebuild the entire list too, including filtered and unchecked questions.
 const selected=new Set(quiz.keys)
 quiz.keys=checked().map(b=>b.key).filter(key=>selected.has(key))
 refreshQuiz({reorder:'initial'})
 const active=$('.quiz-pick.is-current')
 if(active&&!active.hidden)revealQuizPick(active)
 else $('.quiz-sidebar').scrollTop=0
 toast('已恢复初始顺序，保留当前选题和题面')
}
function paintQuizList(reorder){
 const sidebar=$('.quiz-sidebar'),top=sidebar.scrollTop,focused=document.activeElement
 const nodes=$$('.quiz-selection .quiz-pick')
 const order=new Map(quizRows.map((row,i)=>[row.b.key,i]))
 const initial=new Map(checked().map((b,i)=>[b.key,i]))
 const key=node=>node.querySelector('input').dataset.key
 const rank=node=>order.get(key(node))??Infinity
 if(nodes.length&&(reorder||!$('.quiz-group'))){
  const selected=nodes.filter(node=>rank(node)!==Infinity)
  if(reorder==='initial')nodes.sort((a,b)=>initial.get(key(a))-initial.get(key(b)))
  else if(reorder||selected.some((node,i)=>rank(node)!==i))nodes.sort((a,b)=>rank(a)-rank(b))
  groupQuizPicks(nodes)
 }
 $('[data-do="restoreQuizOrder"]').disabled=nodes.every((node,i)=>initial.get(key(node))===i)
 $('[data-do="shuffle"]').disabled=quizRows.length<2
 for(const node of nodes){
  const input=node.querySelector('input'),i=order.get(input.dataset.key),row=quizRows[i]
  input.checked=!!row
  node.classList.toggle('off',!row)
  node.querySelector('.quiz-locate').title=row?'定位到卷面第 '+(i+1)+' 题':'选入练习卷'
  const choice=node.querySelector('.quiz-choice')
  const stamp=row?[i,row.mode,!!row.original].join(':'):''
  if(choice.dataset.stamp!==stamp){
   const mode=choice.contains(focused)&&focused.dataset.mode
   choice.innerHTML=row?`<div data-mix-index="${i}">${mixSwitch(row.mode,!!row.original,i)}</div>`:''
   choice.dataset.stamp=stamp
   if(mode)choice.querySelector('[data-mode="'+mode+'"]')?.focus({preventScroll:true})
  }
  if(row)choice.querySelector('[data-mode="ai"]').title=typeInfo(row.p)
  const message=node.querySelector('.quiz-message')
  message.classList.toggle('reserved',!!(row?.warning||row?.note))
  message.innerHTML=row?quizReviewMessage(row,i):''
 }
 const count=order.size,all=$('.quiz-bar [data-do="toggleAll"]')
 $('#quizSelected').innerHTML=`已选 <b>${count}</b> / ${nodes.length}`
 all.textContent=count&&count===nodes.length?'清空选择':'全选'
 all.disabled=!nodes.length
 filterQuizPicks()
 if(sidebar.contains(focused)&&!focused.closest('[hidden]')&&focused!==document.activeElement)focused.focus({preventScroll:true})
 sidebar.scrollTop=top
}
function revealQuizPick(pick){
 if(!pick)return
 if(pick.hidden){
  $('#quizSearch').value=''
  filterQuizPicks()
 }
 const sidebar=$('.quiz-sidebar'),frame=sidebar.getBoundingClientRect(),rect=pick.getBoundingClientRect()
 const top=frame.top+pick.closest('.quiz-group').querySelector('.quiz-group-head').offsetHeight+2
 if(rect.top<top||rect.height>frame.bottom-top)sidebar.scrollTop+=rect.top-top
 else if(rect.bottom>frame.bottom-4)sidebar.scrollTop+=rect.bottom-frame.bottom+4
}
document.addEventListener('input',({target})=>{
 if(target.id!=='quizSearch')return
 filterQuizPicks()
 $('.quiz-sidebar').scrollTop=0
})
