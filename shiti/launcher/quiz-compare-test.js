// Injected by source-check.zsh into SHITI_QA only. Never send a real print job.
const check=(ok,why)=>{if(!ok)throw Error(why)}
const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms))
const until=async (test,why,tries=150)=>{
 for(let i=0;i<tries;i++){if(test())return;await pause(60)}
 if(test())return
 throw Error(why)
}
const hit=selector=>{
 const el=$(selector)
 check(el&&!el.disabled&&el.getClientRects().length,'unavailable '+selector)
 el.click()
}
const pick=(i,mode)=>'.quiz-pick [data-mix-index="'+i+'"] [data-mode="'+mode+'"]'
const input=key=>'.quiz-pick input[data-key="'+key+'"]'
const stamp=use=>[use.getAttribute('href'),use.closest('svg').getAttribute('viewBox')].join(':')
const figures=node=>Array.from(node.querySelectorAll('.sheet-figure use'),stamp)
const screen=()=>figures($('#preview'))
// Compare each A4 SVG including its text, crops and transforms. Ignore only screen selection and generated clip IDs.
const signature=root=>Array.from(root.querySelectorAll('.sheet-page'),page=>{
 const copy=page.querySelector('.sheet-paper').cloneNode(true)
 copy.querySelectorAll('.quiz-marker').forEach(n=>n.remove())
 copy.querySelectorAll('.is-current').forEach(n=>n.classList.remove('is-current'))
 return copy.outerHTML.replace(/clip\d+/g,'clip')
}).join('')
const sendPrint=shitiPreparePrint,finishPrint=shitiFinishPrint,sendRequest=request,jobs=[]
const output=expected=>{
 check(screen().join()===expected.join(),'A4 order or source')
 const preview=signature($('#preview'))
 for(const pdf of [true,false]){
  const n=jobs.length
  if(pdf)hit('#pdfExport')
  else desktopCommand('print')
  $('.print-check [data-do="continueOutput"]')?.click()
  const job=jobs[n]
  check(jobs.length===n+1&&job.pdf===pdf,'missing or duplicate job')
  check(job.items.join()===expected.join(),'printed both sources or wrong order')
  check(job.html===preview,'A4 layout differs from preview')
 }
}
const compareNative=async()=>{
 const intercept=shitiPreparePrint
 let saved=false
 try{
  shitiFinishPrint=ok=>{saved=ok;finishPrint(ok)}
  shitiPreparePrint=sendPrint
  // source-check.zsh sets both QA file destinations. Print.m never spools a QA job.
  for(const button of ['#pdfExport','#print']){
   saved=false
   hit(button)
   $('.print-check [data-do="continueOutput"]')?.click()
   await until(()=>!shitiPrintJob,'native output '+button,400)
   check(saved&&!$('.dialog'),'failed native output '+button)
  }
 }finally{shitiPreparePrint=intercept;shitiFinishPrint=finishPrint}
}
const snapshot=async name=>{await pause(300);desktopSend('snapshot',{name});await pause(230)}
const pageNodes=()=>$$('#preview .sheet-page')
const currentPage=()=>Number($('#quizPage').textContent.match(/\d+/)?.[0])
const near=(a,b)=>Math.abs(a-b)<1.1
// A nested SVG's WebKit bounding rect may include its entire untrimmed scan.
// Measure the reserved question frame in CSS pixels, not the source image.
const frames=()=>$$('#preview [data-question]').map(g=>{
 const m=g.getScreenCTM()
 return [m.e,m.f,m.a*Number(g.dataset.span),m.d*Number(g.dataset.frameHeight)]
}).flat()
const sameFrames=before=>{
 const after=frames()
 check(before.length===after.length&&before.every((v,i)=>near(v,after[i])),'question or neighbor shifted')
}
const position=()=>{
 const paper=$('.quiz-paper'),side=$('.quiz-sidebar')
 return [paper.scrollTop,paper.scrollLeft,side.scrollTop]
}
const unchanged=async before=>{
 await pause(400)
 const here=position()
 check(before.pos.every((v,i)=>near(v,here[i])),'source switch moved scroll position')
 check(pageNodes().length===before.pages,'source switch repaginated')
 sameFrames(before.frames)
}
const layout=()=>({pos:position(),frames:frames(),pages:pageNodes().length})
const openQuiz=async ()=>{
 desktopCommand('quiz')
 await until(()=>!$('.loading-sources')&&$(pick(7,'ai')),'quiz source lookup')
 check($('.quiz-paper #preview')&&$('.quiz-sidebar .quiz-pick'),'missing quiz panes')
}
const currentPaper=async index=>{
 await until(()=>{
  const here=$$('#preview .sheet-figure.is-current')
  const mark=$('#preview .quiz-marker'),pane=$('.quiz-paper')
  if($$('#preview .quiz-marker').length!==1||here.length!==1||here[0]!==$$('#preview .sheet-figure')[index]||mark?.parentNode!==here[0].parentNode)return false
  // WebKit includes the whole clipped source image in the nested SVG bounds.
  // The highlight is drawn at the actual visible question bounds.
  const rect=mark.getBoundingClientRect(),r=pane.getBoundingClientRect()
  const visibleHeight=Math.min(rect.bottom,r.bottom)-Math.max(rect.top,r.top)
  return visibleHeight>=Math.min(rect.height,r.height-24)-1&&pane.contains(document.elementFromPoint(rect.left+30,rect.top+24))
 },'A4 focus lost at question '+(index+1),20)
 check($(input(quiz.keys[index])).closest('.quiz-pick').classList.contains('is-current'),'selection not linked')
}
try{
 const start=examGroups()[0]
 check(catalog.length===4&&start?.length===4&&start.every(p=>
  p.title==='二年级数学单元练习（合成样例）'&&!p.teacher&&draft(p)?.length===2
 ),'need a fresh teacher fixture')
 let cloud=false
 request=async (path,...args)=>{
  if(['matchPDF','recognize','recognizeGroup'].includes(path)){
   cloud=true
   throw Error('cloud request attempted')
  }
  return sendRequest(path,...args)
 }
 shitiPreparePrint=(boxes,options,pdf)=>{
  const template=document.createElement('template')
  template.innerHTML=printMarkup(boxes,options)
  check(!template.content.querySelector('.quiz-marker,.is-current,.quiz-inline,button'),'printed UI decoration')
  jobs.push({pdf,items:figures(template.content),html:signature(template.content)})
 }
 for(const p of start)Object.assign(state(p),{boxes:draft(p).map(b=>({...b,ok:true})),draft:null})
 invalidateSelections()
 save()
 await flush()
 await openQuiz()
 check($(pick(7,'original'))?.disabled,'original enabled without PDF')
 const onlyAI=screen()
 check(onlyAI.length===8&&onlyAI.every(x=>x.startsWith('#aiPrintQuestion')),'AI fallback')
 output(onlyAI)

 const pdf=Uint8Array.from(atob('__A4__'),c=>c.charCodeAt(0))
 const mappings=start.map(p=>({id:p.id,sha:p.body,number:p.part,half:'full',rotation:0}))
 await perform('linkPDF',{id:start[0].id,mappings},pdf)
 await until(()=>$('#editor')?.contentDocument?.querySelector('#cards .card'),'editor')
 check(examGroups()[0].every(p=>p.teacher?.reliable),'registration')
 await openQuiz()
 await flush()
 const revision=rev,order=[...quiz.keys],original=screen()
 check(original.length===8&&original.every((s,i)=>s.startsWith('#teacherSheet'+get(order[i]).pid+':')),'original order')
 check(pageNodes().length>1&&frames().length===32&&frames().every(Number.isFinite),'need multiple A4 pages and fixed frames')
 // A nominal PNG with bad bytes must stop before the native job. The error
 // should locate both the sheet and the question, without leaking a URL.
 const originalFetch=window.fetch
 try{
  window.fetch=(url,...args)=>new URL(url,location.href).pathname.endsWith('/aligned.png')?
    Promise.resolve(new Response('not a PNG',{headers:{'Content-Type':'image/png'}})):originalFetch(url,...args)
  await sendPrint(quizPlan.boxes,quizPlan.options,true)
  const error=$('.task-error .modbody')?.textContent||''
  check(!shitiPrintJob&&!$('#prints').childElementCount&&error.includes('第 1 页 · 第 1 题')&&
    error.includes('图片无法显示')&&!error.includes('http'),'broken image not located')
  closeDialog()
 }finally{window.fetch=originalFetch}
 const pageCopy=pageNodes()[0].cloneNode(true),frame=pageCopy.querySelector('.sheet-figure')
 frame.setAttribute('y','2000')
 let blocked=false
 try{checkFrame(frame)}catch(e){blocked=e.message.includes('超出纸张')}
 check(blocked,'overflow was not blocked')
 const list=$('.quiz-sidebar'),paper=$('.quiz-paper')
 const sameTop=(node,y)=>near(node.scrollTop,y)
 const numbers=node=>(node.textContent.match(/\d+/g)||[]).map(Number)
 const search=value=>{
  const field=$('#quizSearch')
  field.value=value
  field.dispatchEvent(new Event('input',{bubbles:true}))
  return $$('.quiz-pick').filter(row=>row.getClientRects().length)
 }
 const matches=search('白 菜')
 check(matches.length===1&&matches[0].querySelector('.quiz-summary').textContent.replace(/\s/g,'').includes('白菜'),'search stem')
 const cabbage=matches[0].querySelector('input').dataset.key
 hit(input(cabbage))
 check(quiz.keys.join()===order.filter(key=>key!==cabbage).join(),'filter lost hidden picks')
 hit(input(cabbage))
 check(quiz.keys.join()===order.join(),'reselected question out of order')
 check(search('没有这样的题目').length===0&&!$('.quiz-group:not([hidden])')&&
  $('.quiz-no-match').getClientRects().length,'search no results')
 check(search(start[0].title).length===8&&search('').length===8,'search by paper and reset')
 check(order.join()===quiz.keys.join(),'search changed picks')
 output(original)

 const zoom=()=>Number($('#quizFit').textContent.replace('%',''))
 const width=()=>pageNodes()[0].getBoundingClientRect().width
 paper.scrollTop=0
 await until(()=>currentPage()===1,'reset page after search')
 const firstWidth=width()
 check(zoom()===100&&currentPage()===1&&$('#quizPrev').disabled&&!$('#quizNext').disabled,'initial zoom and paging')
 hit('#quizLarger')
 await until(()=>zoom()>100&&width()>firstWidth,'zoom in')
 output(original)
 hit('#quizFit')
 await until(()=>zoom()===100&&near(width(),firstWidth),'fit width')
 hit('#quizSmaller')
 await until(()=>zoom()<100&&width()<firstWidth,'zoom out')
 hit('#quizFit')
 await until(()=>near(width(),firstWidth),'reset zoom')
 for(let i=2;i<=pageNodes().length;i++){
  const y=paper.scrollTop
  hit('#quizNext')
  await until(()=>currentPage()===i&&paper.scrollTop>y,'next page '+i)
 }
 check($('#quizNext').disabled&&!$('#quizPrev').disabled,'last page boundary')
 for(let i=pageNodes().length-1;i>0;i--){
  const y=paper.scrollTop
  hit('#quizPrev')
  await until(()=>currentPage()===i&&paper.scrollTop<y,'previous page '+i)
 }
 check($('#quizPrev').disabled&&order.join()===quiz.keys.join(),'page controls changed picks')
 await pause(400)
 // Capture both sources by stable question key. Each page repeats the local IDs.
 const globalLayout=layout()
 hit('#quizSources [data-mode="ai"]')
 await unchanged(globalLayout)
 const ai=screen()
 check(ai.length===8&&ai.every(s=>s.startsWith('#aiPrintQuestion')),'AI after registration')
 output(ai)
 hit('#quizSources [data-mode="original"]')
 await unchanged(globalLayout)
 const refs=new Map(order.map((key,i)=>[key,{original:original[i],ai:ai[i]}]))
 const chosen=new Set()
 const verify=()=>{
  const expected=quiz.keys.map((key,i)=>{
   const mode=chosen.has(key)?'ai':'original'
   const row=$(input(key))?.closest('.quiz-pick')
   check(row&&$(pick(i,mode))?.closest('.quiz-pick')===row,'sidebar order '+i)
   check($(pick(i,mode)).getAttribute('aria-pressed')==='true','sidebar selection '+i)
   const ref=refs.get(key)[mode]
   check(row.querySelector('.quiz-summary')?.textContent.trim()&&row.querySelector('.quiz-meta')?.textContent.trim(),'question summary '+i)
   return ref
  })
  const aiCount=quiz.keys.filter(key=>chosen.has(key)).length
  check(numbers($('.quiz-layout .mix-stat')).join()===[expected.length-aiCount,aiCount].join(),'source counts')
  check(numbers($('#quizSelected')).join()===[expected.length,order.length].join(),'selected count')
  output(expected)
 }
 verify()
 // Start on page 1. Scroll the last source switch into view without touching the paper.
 paper.scrollTop=0
 const last=$(pick(7,'ai')).getBoundingClientRect()
 list.scrollTop+=last.top+last.height/2-list.getBoundingClientRect().top-list.clientHeight/2
 await pause(100)
 const sidebarY=list.scrollTop
 check(sameTop(paper,0),'list scrolled paper')
 check(sidebarY>0||list.scrollHeight<=list.clientHeight,'sidebar did not scroll')
 const lastSwitch=async()=>{
  hit(pick(7,'ai'))
  chosen.add(order[7])
  await currentPaper(7)
  check(paper.scrollTop>0&&sameTop(list,sidebarY),'last jump moved sidebar')
  verify()
 }
 await lastSwitch()
 await snapshot('quiz-paper-last')
 // Preserve both scroll positions and the footprint of every question, including
 // neighbors on adjacent sheets, when changing the visible question in place.
 const bottomLayout=layout()
 check(bottomLayout.pos[0]>0&&$$('.quiz-inline [data-mode]').length===2&&!$('#preview .quiz-inline'),'inline controls')
 const marker=()=>{
  const {left,top,width,height}=$('#preview .quiz-marker').getBoundingClientRect()
  return [left,top,width,height]
 }
 const lastFrame=marker()
 for(const mode of ['original','ai']){
  const inline='.quiz-inline [data-mode="'+mode+'"]'
  hit(inline)
  if(mode==='ai')chosen.add(order[7])
  else chosen.delete(order[7])
  await unchanged(bottomLayout)
  await currentPaper(7)
  check($(inline).getAttribute('aria-pressed')==='true','inline source selection')
  check(marker().every((v,i)=>near(v,lastFrame[i])),'current highlight resized or moved')
  verify()
 }
 hit('#quizSources [data-mode="ai"]')
 await unchanged(bottomLayout)
 output(ai)
 hit('#quizSources [data-mode="original"]')
 await unchanged(bottomLayout)
 output(original)
 hit(pick(7,'ai'))
 await unchanged(bottomLayout)
 verify()
 // A manual scroll can hide the current question. Re-clicking its active
 // source must locate it again without changing either source or selection.
 paper.scrollTop=0
 await pause(500)
 check(sameTop(paper,0)&&sameTop(list,sidebarY),'manual paper scroll linked to list')
 await lastSwitch()
 await pause(450)
 const paperY=paper.scrollTop
 list.scrollTop=0
 await pause(500)
 check(sameTop(paper,paperY)&&sameTop(list,0),'manual list scroll linked to paper')
 const first=$(input(order[0])).closest('.quiz-pick').querySelector('.quiz-locate')
 check(first&&!first.disabled,'no first question target')
 first.click()
 await currentPaper(0)
 check($(input(order[0])).checked&&quiz.keys.join()===order.join(),'locating changed selection')
 verify()
 await pause(450)
 const firstLayout=layout()
 hit(pick(0,'ai'))
 chosen.add(order[0])
 await unchanged(firstLayout)
 await currentPaper(0)
 verify()
 hit(pick(0,'original'))
 chosen.delete(order[0])
 await unchanged(firstLayout)
 await currentPaper(0)
 verify()
 await snapshot('quiz-paper-first')

 // Selecting a question in the preview highlights its row without changing the selection set.
 const second=$('#preview [data-question="2"]')
 const bounds=second.getScreenCTM(),panel=paper.getBoundingClientRect()
 paper.scrollTop+=bounds.f-panel.top-15
 await pause(200)
 const visibleTop=paper.scrollTop
 search('没有这样的题目')
 second.dispatchEvent(new MouseEvent('click',{bubbles:true}))
 await currentPaper(1)
 check($('#quizSearch').value===''&&$(input(order[1])).getClientRects().length,'restore hidden selection from preview')
 check(sameTop(paper,visibleTop)&&quiz.keys.join()===order.join(),'preview click changed position or picks')
 verify()

 const oldTitle=quiz.title
 hit('[data-do="quizSettings"]')
 $('#quizTitle').value='仅供取消的测试标题'
 $('#quizTitle').dispatchEvent(new Event('input',{bubbles:true}))
 hit('#answers')
 hit('.dialog [data-do="close"]')
 check(quiz.title===oldTitle&&!quiz.answers,'cancelled settings applied')
 verify()
 hit('[data-do="quizSettings"]')
 const title='组卷验收样例'
 $('#quizTitle').value=title
 $('#quizTitle').dispatchEvent(new Event('input',{bubbles:true}))
 hit('#answers')
 hit('[data-do="applyQuizSettings"]')
 check(!$('.dialog')&&quiz.title===title&&quiz.answers&&$('#preview').textContent.includes(title)&&
  $('#preview').textContent.includes('参考答案')&&pageNodes().length>firstLayout.pages,'apply quiz settings')
 verify()
 await compareNative()

 hit('.quiz .more-trigger')
 hit('[data-do="shuffle"]')
 check(quiz.keys.join()!==order.join(),'shuffle ignored')
 verify()
 hit('.quiz .more-trigger')
 hit('[data-do="restoreQuizOrder"]')
 check(quiz.keys.join()===order.join()&&quiz.title===title&&quiz.answers,'restore order and settings')
 verify()
 hit('.quiz .more-trigger')
 hit('[data-do="shuffle"]')
 const removed=quiz.keys.find(key=>!chosen.has(key))
 hit(input(removed))
 check(quiz.keys.length===7&&!quiz.keys.includes(removed),'unchecked question retained')
 verify()
 hit(input(order[7]))
 check(quiz.keys.length===6&&!quiz.keys.includes(order[7]),'active question retained')
 verify()
 hit('[data-do="toggleAll"]')
 check(quiz.keys.length===8,'select all missing')
 verify()
 hit('[data-do="toggleAll"]')
 check(!quiz.keys.length&&!$('#preview .sheet-figure,.quiz-marker')&&$('#print').disabled&&$('#pdfExport').disabled,'empty selection')
 check($('#quizPrev').disabled&&$('#quizNext').disabled&&$('#quizLarger').disabled&&$('#quizSmaller').disabled,'empty controls')
 await flush()
 check(!cloud&&rev===revision,'view or source switches touched cloud or archive')
 return 'OK'
}catch(e){
 return 'Quiz scroll '+String(e.message).slice(0,130)+' '+String(e.line||'')
}finally{
 shitiPreparePrint=sendPrint
 shitiFinishPrint=finishPrint
 request=sendRequest
}
