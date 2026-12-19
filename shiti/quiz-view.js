// Keep the selection list mounted. Only the A4 pane moves when a source
// changes, even if the new crop moves other questions to different pages.
function builder(){
 const output=outputButtons('pdfExport','print',true,true)+
   moreActions(btn('smart','优先待复习','spark')+btn('shuffle','打乱顺序','shuffle'))
 return `${lead('生成练习卷','从已确认的错题中选题，预览空白卷面。',output)}
 <div class="columns quiz-layout">
  <div class="quiz-sidebar">
   <section class="panel">${head('选择题目','toggleAll','全选')}
    <div class="checklist">${checked().map(quizPick).join('')||empty('请先在校对页确认选题','go:spark')}</div>
    ${pending().length?`<div class="notice">${icon('info',16)}待确认的题目不会加入练习卷。</div>`:''}
   </section>
   <section class="panel block">${head('卷面设置')}
    <label class="control"><span>标题</span><input type="text" id="quizTitle" value="${esc(quiz.title)}" maxlength="28"></label>
    ${formatControls(quiz)}
   </section>
  </div>
  <section class="panel preview-panel">
   <div class="splitrow"><h3>打印预览</h3><small id="count" role="status"></small></div>
   <div id="quizSources"></div>
   <div class="quiz-paper" tabindex="0" aria-label="A4 打印预览"><div id="preview"></div></div>
  </section>
 </div>`
}
function quizPick(b){
 const m=meta(b),p=pageFor(b)
 return `<div class="quiz-pick">
   <div class="quiz-entry">
    <input type="checkbox" data-key="${esc(b.key)}" aria-label="选入练习卷 · ${esc(m.topic)} · ${esc(m.title)}">
    <button type="button" class="quiz-locate">
     <span class="quiz-caption"><strong>${esc(m.topic)}</strong><small>${esc(p.subject)} · ${esc(m.title)}　${status(b)}</small>${paperCount()>1?'<small>'+esc(pageName(p))+'</small>':''}</span>
     <span class="mini"></span>
    </button>
   </div>
   <div class="quiz-choice"></div>
  </div>`
}
function preview(){return makeQuizPlan()}
function paintQuizChoices(reorder){
 const sidebar=$('.quiz-sidebar'),top=sidebar.scrollTop
 $('#quizSources').innerHTML=quizRows.length?mixTools(quizRows):''
 const order=new Map(quizRows.map((row,i)=>[row.b.key,i]))
 const choices=new Map(checked().map(b=>[b.key,b]))
 const nodes=$$('.quiz-pick')
 if(reorder){
  const rank=node=>order.get(node.querySelector('[data-key]').dataset.key)??Infinity
  $('.checklist').append(...nodes.sort((a,b)=>rank(a)-rank(b)))
 }
 for(const node of nodes){
  const input=node.querySelector('[data-key]'),key=input.dataset.key
  const i=order.get(key),row=quizRows[i],pick=node.querySelector('.quiz-locate')
  input.checked=!!row
  pick.title=row?'定位到卷面第 '+(i+1)+' 题':'选入练习卷'
  const note=row?mixNote(row):''
  const source=quizPlan.boxes[i]||choices.get(key)
  // Match the exact printable crop, including any isolated white margins removed.
  const item=source.printTrim?{...source,...source.printTrim}:source
  const mini=node.querySelector('.mini')
  const stamp=JSON.stringify([item.printLayer,item.x,item.y,item.w,item.h,item.poly])
  if(mini.dataset.crop!==stamp){
   mini.innerHTML=crop(item,true,false,item.printLayer)
   mini.dataset.crop=stamp
  }
  const panel=node.querySelector('.quiz-choice')
  const html=row?`<div data-mix-index="${i}">${mixSwitch(row.mode,!!row.original,i)}</div>${note?`<small class="mix-note" title="${esc(note)}">${esc(note)}</small>`:''}`:''
  if(panel.innerHTML!==html)panel.innerHTML=html
 }
 sidebar.scrollTop=top
 const count=quizRows.length
 $('#count').textContent=`A4 · ${count} 道题 · ${$$('#preview .sheet-page').length} 页`
 $('#print').disabled=$('#pdfExport').disabled=!count||!!$('.loading-sources')
 $('[data-do="toggleAll"]').innerHTML=(count===choices.size?'清空':'全选')+icon('next',14)
}

// WebKit's bounding rect for a clipped nested SVG may include the entire
// source scan. Measure the actual printed crop, including its question number.
function markQuizQuestion(key,scroll=false){
 const root=$('.quiz-layout'),paper=$('.quiz-paper')
 root.querySelectorAll('.is-current').forEach(el=>el.classList.remove('is-current'))
 paper.querySelector('.quiz-marker')?.remove()
 const index=quizRows.findIndex(row=>row.b.key===key)
 if(index<0){delete root.dataset.current;paper.style.removeProperty('--end-room');return}
 root.dataset.current=key
 const pick=root.querySelector('.quiz-pick [data-mix-index="'+index+'"]').closest('.quiz-pick')
 const cell=paper.querySelector('[data-question="'+(index+1)+'"]')
 const figure=cell.querySelector('.sheet-figure')
 pick.classList.add('is-current')
 figure.classList.add('is-current')
 const mark=document.createElementNS('http://www.w3.org/2000/svg','rect')
 mark.setAttribute('class','quiz-marker')
 for(const [k,v] of Object.entries({x:-8,y:-6,width:Number(cell.dataset.span)+16,height:figure.y.baseVal.value+figure.height.baseVal.value+12,rx:10}))
  mark.setAttribute(k,v)
 cell.prepend(mark)
 if(!scroll)return
 // Prefer the clicked row's height on screen, but keep the whole question
 // visible at either edge. Never scroll an ancestor or the selection list.
 paper.style.removeProperty('--end-room')
 const left=pick.getBoundingClientRect(),frame=paper.getBoundingClientRect(),rect=mark.getBoundingClientRect()
 const desired=left.top+left.height/2-frame.top-rect.height/2
 const y=Math.max(10,Math.min(desired,paper.clientHeight-rect.height-12))
 const top=paper.scrollTop+rect.top-frame.top-y
 // A short last page may run out of scroll range before the two rows align.
 // Reserve only the missing room below the paper, outside the print tree.
 const extra=Math.ceil(top+paper.clientHeight-paper.scrollHeight)
 if(extra>0)paper.style.setProperty('--end-room',extra+'px')
 const smooth=scroll==='click'&&!matchMedia('(prefers-reduced-motion: reduce)').matches
 paper.scrollTo({top,behavior:smooth?'smooth':'auto'})
}
function refreshQuiz({key,reorder=false}={}){
 const root=$('.quiz-layout'),paper=$('.quiz-paper'),top=paper.scrollTop
 $('#preview').innerHTML=preview()
 paintQuizChoices(reorder)
 paper.scrollTop=top
 markQuizQuestion(key||root.dataset.current,key?'click':reorder)
}
function switchQuizSource(mode,index){
 const row=quizRows[index]
 if(row?.mode===mode)return markQuizQuestion(row.b.key,'click')
 changeMix(quizRows,mode,index)
 refreshQuiz({key:row?.b.key})
 const group=row?'.quiz-pick [data-mix-index="'+index+'"]':'#quizSources'
 $(group+' [data-mode="'+mode+'"]')?.focus({preventScroll:true})
}
document.addEventListener('click',event=>{
 const pick=event.target.closest('.quiz-locate')
 if(!pick||busy)return
 const input=pick.closest('.quiz-pick').querySelector('[data-key]')
 if(input.checked)markQuizQuestion(input.dataset.key,'click')
 else input.click()
})
