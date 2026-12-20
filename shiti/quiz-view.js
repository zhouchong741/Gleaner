// Selection, switching and navigation are transient. The printable SVG is
// generated from the same plan as the preview, without preview controls.
function builder(){
 const output=btn('quizSettings','卷面设置','settings')+outputButtons('pdfExport','print',true,true)+
   moreActions(btn('smart','优先待复习','spark')+btn('shuffle','打乱顺序','shuffle')+
    btn('restoreQuizOrder','恢复初始顺序','reset')+btn('resetQuizSources','恢复默认题面','file'))
 return `<div class="splitrow lead"><h2>生成练习卷</h2><div class="row">${output}</div></div>
 <div class="columns quiz-layout">
  ${quizListPanel()}
  <section class="panel preview-panel" aria-label="打印预览">
   <div class="quiz-bar quiz-toolbar">
    <h3>打印预览</h3><small id="count" role="status"></small><div class="mix-stat" role="status"></div>
    <button class="pending-count" data-do="reviewPending" hidden></button>
    <div class="quiz-dock"></div>
    <div class="quiz-tools">
     <button id="quizSmaller" title="缩小" aria-label="缩小">−</button>
     <button id="quizFit" title="适应宽度" aria-label="适应宽度">100%</button>
     <button id="quizLarger" title="放大" aria-label="放大">${icon('plus',16)}</button>
     <span class="divider"></span>
     <button id="quizPrev" title="上一页" aria-label="上一页">${icon('back',16)}</button>
     <span id="quizPage"></span>
     <button id="quizNext" title="下一页" aria-label="下一页">${icon('next',16)}</button>
    </div>
   </div>
   <div class="quiz-paper" tabindex="0" aria-label="A4 打印预览">
    <div id="preview"></div><div class="quiz-floats"></div>
   </div>
  </section>
 </div>`
}

function openQuizSettings(){
 const currentKey=$('.quiz-layout').dataset.current
 const index=quizRows.findIndex(row=>row.b.key===currentKey)
 const faces=index<0?'按原卷自动匹配中文和数字字体':'第 '+(index+1)+' 题 · '+typeInfo(quizRows[index].p)
 modal('卷面设置',`<label class="control"><span>练习卷标题</span>
  <input type="text" id="quizTitle" value="${esc(quiz.title)}" maxlength="28"></label>${formatControls(quiz)}
  <div class="quiz-font-info"><b>AI 整理 · 字体自动匹配</b><span>${esc(faces)}</span></div>`,
  btn('close','取消')+btn('applyQuizSettings','应用设置','','primary'),'small quiz-settings')
}
function applyQuizSettings(){
 if(route!=='quiz'||!$('.quiz-settings'))return
 Object.assign(quiz,{title:$('#quizTitle').value.trim()||'错题重练',space:Number($('#space').value),
  showNumber:$('#showNumber').checked,answers:$('#answers').checked})
 closeDialog()
 refreshQuiz()
}

function preview(){return makeQuizPlan()}
function paintQuizChoices(reorder){
 const n=quizRows.length,original=mixCount(quizRows),loading=!!$('.quiz-layout.loading-sources')
 $('#quizSources').innerHTML='<span>整卷题面</span>'+globalSwitch(quizRows,true)
 if(!n)for(const button of $$('#quizSources button'))button.disabled=true
 paintQuizList(reorder)
 const summary=`A4 · ${n} 道题 · ${$$('#preview .sheet-page').length} 页`
 $('#count').textContent=loading?'正在读取本机原题…':summary
 const stat=$('.quiz-toolbar .mix-stat')
 stat.innerHTML=`<span>原题 <b>${original}</b></span><span>AI 整理 <b>${n-original}</b></span>`
 stat.title=summary+' · '+mixInfo(quizRows)
 const pending=quizRows.filter(mixNote).length,badge=$('.quiz-toolbar .pending-count')
 badge.hidden=!pending||loading
 badge.textContent='待核对 '+pending+' 题'
 badge.title='逐题对照原卷和打印题面'
 $('#print').disabled=$('#pdfExport').disabled=!n||loading
 $('[data-do="resetQuizSources"]').disabled=loading||!quizChoices().size
 for(const id of ['quizSmaller','quizLarger','quizFit'])$('#'+id).disabled=!n
}

// The nested SVG can report the bounds of the whole underlying scan in
// WebKit. Measure the printed cell, not the source image or its clip path.
function quizFrame(cell){
 const m=cell.getScreenCTM()
 const width=Number(cell.dataset.span)*m.a,height=Number(cell.dataset.frameHeight)*m.d
 return {left:m.e,top:m.f,width,height,right:m.e+width,bottom:m.f+height,unit:m.d}
}

// Decouple HTML controls from the print tree. Keep them out of the way of
// long titles, source warnings and original question numbers at any zoom.
function placeQuizControls(){
 const paper=$('.quiz-paper'),dock=$('.quiz-dock'),floats=$('.quiz-floats')
 if(!paper)return
 const frame=paper.getBoundingClientRect(),current=$('.quiz-layout').dataset.current
 const content=document.createDocumentFragment()
 let docked=null
 for(const [index,cell] of $$('#preview [data-question]').entries()){
  const row=quizRows[index],active=row.b.key===current
  const box=quizFrame(cell),center=box.top+15.5*box.unit
  const right=cell.querySelector('[data-source-label]')?.getBoundingClientRect().left??box.right
  let left=box.left
  for(const text of cell.children){
   if(text.tagName==='text'&&!text.hasAttribute('data-source-label')&&Number(text.getAttribute('y'))<=24)
    left=Math.max(left,text.getBoundingClientRect().right)
  }
  const el=document.createElement('div')
  const review=mixNote(row)&&box.unit>=.64&&right-left>=(active?208:148)
  const end=right-(review?80:0)
  if(active){
   el.className='quiz-inline'
   el.dataset.mixIndex=index
   const move=end-left<128||box.unit<.64||end>frame.right||end-116<frame.left
   el.innerHTML=mixSwitch(row.mode,!!row.original,index,move?'':'preview')
   el.querySelector('[data-mode="ai"]').title=typeInfo(row.p)
   if(move){
    const title=document.createElement('span')
    title.textContent='第 '+(index+1)+' 题'
    el.prepend(title)
    docked=el
    continue
   }
  }else{
   if(right-left<67||box.unit<.64)continue
   el.className='quiz-source-label '+row.mode
   el.textContent=row.mode==='ai'?'AI 整理':'原题'
   el.setAttribute('aria-hidden','true')
  }
  el.style.left=(end-frame.left+paper.scrollLeft-(right<box.right?10:1))+'px'
  el.style.top=(center-frame.top+paper.scrollTop)+'px'
  content.append(el)
  if(review){
   const hint=document.createElement('div')
   hint.className='quiz-review-flag'
   hint.style.left=(right-frame.left+paper.scrollLeft-(right<box.right?10:1))+'px'
   hint.style.top=el.style.top
   hint.innerHTML=reviewButton(row,index)
   content.append(hint)
  }
 }
 floats.replaceChildren(content)
 dock.replaceChildren(...(docked?[docked]:[]))
}

function markQuizQuestion(key,scroll=false){
 const root=$('.quiz-layout'),paper=$('.quiz-paper')
 root.querySelectorAll('.is-current').forEach(el=>el.classList.remove('is-current'))
 paper.querySelector('.quiz-marker')?.remove()
 const index=quizRows.findIndex(row=>row.b.key===key)
 if(index<0){
  delete root.dataset.current
  paper.style.removeProperty('--end-room')
  placeQuizControls()
  return
 }
 root.dataset.current=key
 const pick=root.querySelector('.quiz-pick [data-mix-index="'+index+'"]').closest('.quiz-pick')
 const cell=paper.querySelector('[data-question="'+(index+1)+'"]')
 pick.classList.add('is-current')
 cell.querySelector('.sheet-figure').classList.add('is-current')
 const mark=document.createElementNS('http://www.w3.org/2000/svg','rect')
 const span=Number(cell.dataset.span),height=Number(cell.dataset.frameHeight)
 for(const [k,v] of Object.entries({class:'quiz-marker',x:-8,y:-6,width:span+16,height:height+12,rx:10}))
  mark.setAttribute(k,v)
 cell.prepend(mark)
 if(scroll){
  // Align the chosen question with the list when possible. The extra room
  // at the bottom belongs to the viewport only, never to the printed sheet.
  paper.style.removeProperty('--end-room')
  const left=pick.getBoundingClientRect(),frame=paper.getBoundingClientRect(),rect=mark.getBoundingClientRect()
  const desired=pick.hidden?(frame.height-rect.height)/2:left.top+left.height/2-frame.top-rect.height/2
  const y=Math.max(10,Math.min(desired,paper.clientHeight-rect.height-12))
  const top=paper.scrollTop+rect.top-frame.top-y
  const extra=Math.ceil(top+paper.clientHeight-paper.scrollHeight)
  if(extra>0)paper.style.setProperty('--end-room',extra+'px')
  paper.scrollTop=top
  if(rect.left<frame.left||rect.right>frame.right)paper.scrollLeft+=rect.left+rect.width/2-frame.left-paper.clientWidth/2
 }
 placeQuizControls()
 updateQuizPage()
}

function updateQuizPage(){
 const paper=$('.quiz-paper')
 if(!paper)return
 const pages=$$('#preview .sheet-page'),line=paper.getBoundingClientRect().top+paper.clientHeight*.45
 let index=0
 for(let i=1;i<pages.length;i++)if(pages[i].getBoundingClientRect().top<=line)index=i
 $('#quizPage').textContent=(pages.length?index+1:0)+' / '+pages.length
 $('#quizPrev').disabled=!index
 $('#quizNext').disabled=index+1>=pages.length
 return index
}
function turnQuizPage(delta){
 const paper=$('.quiz-paper'),page=$$('#preview .sheet-page')[updateQuizPage()+delta]
 if(!page)return
 paper.scrollTop+=page.getBoundingClientRect().top-paper.getBoundingClientRect().top-12
 const i=Number(page.querySelector('[data-question]')?.dataset.question)-1
 locateQuizRow(i)
}
function locateQuizRow(index){
 const row=quizRows[index]
 markQuizQuestion(row?.b.key)
 if(row)revealQuizPick($('.quiz-pick [data-mix-index="'+index+'"]').closest('.quiz-pick'))
}
function setQuizZoom(zoom){
 const paper=$('.quiz-paper'),preview=$('#preview'),before=$('.quiz-marker')
 const anchor=before||$$('#preview .sheet-page')[updateQuizPage()]
 const frame=paper.getBoundingClientRect(),rect=anchor?.getBoundingClientRect()
 const old=parseInt($('#quizFit').textContent)
 const center=paper.scrollTop+paper.clientHeight/2
 $('#quizFit').textContent=zoom+'%'
 preview.style.width=zoom+'%'
 if(rect&&rect.top<frame.bottom&&rect.bottom>frame.top)
  paper.scrollTop+=anchor.getBoundingClientRect().top-rect.top
 else paper.scrollTop=center*zoom/old-paper.clientHeight/2
 paper.scrollLeft=Math.max(0,(paper.scrollWidth-paper.clientWidth)/2)
 sizeQuizPreview()
}
function sizeQuizPreview(){
 const paper=$('.quiz-paper')
 if(!paper)return
 const zoom=parseInt($('#quizFit').textContent)
 $('#quizLarger').disabled=!quizRows.length||zoom>=160
 $('#quizSmaller').disabled=!quizRows.length||zoom<=70
 $('.quiz-layout').style.setProperty('--quiz-row',Math.max(82,Math.min(122,paper.clientWidth*.13))+'px')
 placeQuizControls()
 updateQuizPage()
}
const quizResize=new ResizeObserver(entries=>{
 for(const {target} of entries){
  if(!target.isConnected)quizResize.unobserve(target)
  else sizeQuizPreview()
 }
})
function bindQuizPreview(){
 const paper=$('.quiz-paper')
 quizResize.disconnect()
 quizResize.observe(paper)
 let lastLeft=paper.scrollLeft
 paper.addEventListener('scroll',()=>{
  if(lastLeft!==paper.scrollLeft){
   lastLeft=paper.scrollLeft
   placeQuizControls()
  }
  updateQuizPage()
 },{passive:true})
 $('#quizSmaller').onclick=()=>setQuizZoom(parseInt($('#quizFit').textContent)-10)
 $('#quizLarger').onclick=()=>setQuizZoom(parseInt($('#quizFit').textContent)+10)
 $('#quizFit').onclick=()=>setQuizZoom(100)
 $('#quizPrev').onclick=()=>turnQuizPage(-1)
 $('#quizNext').onclick=()=>turnQuizPage(1)
 paper.addEventListener('click',e=>{
  if(busy||!e.target.closest('#preview .sheet-page'))return
  const cell=e.target.closest('[data-question]')||$$('#preview [data-question]').find(g=>{
   const r=quizFrame(g)
   return e.clientX>=r.left&&e.clientX<=r.right&&e.clientY>=r.top&&e.clientY<=r.bottom
  })
  if(cell)locateQuizRow(Number(cell.dataset.question)-1)
 })
}

function refreshQuiz({key,reorder=false}={}){
 const root=$('.quiz-layout'),paper=$('.quiz-paper'),sidebar=$('.quiz-sidebar')
 // WebKit may clamp scrollTop while it replaces the source switch above the list.
 const listTop=sidebar.scrollTop
 const {scrollTop,scrollLeft}=paper,previous=root.dataset.current
 $('#preview').innerHTML=preview()
 paintQuizChoices(reorder)
 sidebar.scrollTop=listTop
 paper.scrollTop=scrollTop
 paper.scrollLeft=scrollLeft
 markQuizQuestion(key||previous||quizRows[0]?.b.key,!!key||reorder)
 const zoom=parseInt($('#quizFit').textContent)
 $('#quizLarger').disabled=!quizRows.length||zoom>=160
 $('#quizSmaller').disabled=!quizRows.length||zoom<=70
 updateQuizPage()
}
function switchQuizSource(mode,index,fromPreview=false){
 const row=quizRows[index],key=row?.b.key
 const marker=$('.quiz-marker')?.getBoundingClientRect(),frame=$('.quiz-paper').getBoundingClientRect()
 const visible=marker&&marker.bottom>frame.top&&marker.top<frame.bottom&&marker.right>frame.left&&marker.left<frame.right
 const locate=row&&(key!==$('.quiz-layout').dataset.current||!visible)
 if(row?.mode===mode){
  if(locate)markQuizQuestion(key,true)
 }else{
  changeMix(quizRows,mode,index)
  // Only a new or fully offscreen question should trigger a positioning scroll.
  refreshQuiz({key:locate?key:undefined})
 }
 const group=!row?'#quizSources':fromPreview?'.quiz-inline':'.quiz-pick [data-mix-index="'+index+'"]'
 $(group+' [data-mode="'+mode+'"]')?.focus({preventScroll:true})
}

document.addEventListener('click',event=>{
 const pick=event.target.closest('.quiz-locate')
 if(!pick||busy)return
 const input=pick.closest('.quiz-pick').querySelector('[data-key]')
 if(input.checked)markQuizQuestion(input.dataset.key,true)
 else input.click()
})
