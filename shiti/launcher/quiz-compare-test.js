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
const sendPrint=shitiPreparePrint,sendRequest=request,jobs=[]
const output=expected=>{
 check(screen().join()===expected.join(),'A4 order or source')
 for(const pdf of [true,false]){
  const n=jobs.length
  if(pdf)hit('#pdfExport')
  else desktopCommand('print')
  const job=jobs[n]
  check(jobs.length===n+1&&job.pdf===pdf,'missing or duplicate job')
  check(job.items.join()===expected.join(),'printed both sources or wrong order')
 }
}
const snapshot=async name=>{await pause(300);desktopSend('snapshot',{name});await pause(230)}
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
 },'A4 focus lost at question '+(index+1),8)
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
  check(!template.content.querySelector('.quiz-marker,.is-current'),'printed UI decoration')
  jobs.push({pdf,items:figures(template.content)})
 }
 for(const p of start)Object.assign(state(p),{boxes:draft(p).map(b=>({...b,ok:true})),draft:null})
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
 check($$('#preview .sheet-page').length>1,'need multiple A4 pages')
 // Capture both sources by stable question key. Each page repeats the local IDs.
 hit('#quizSources [data-mode="ai"]')
 const ai=screen()
 check(ai.length===8&&ai.every(s=>s.startsWith('#aiPrintQuestion')),'AI after registration')
 hit('#quizSources [data-mode="original"]')
 const refs=new Map(order.map((key,i)=>[key,{original:original[i],ai:ai[i]}]))
 const chosen=new Set()
 const verify=()=>{
  const expected=quiz.keys.map((key,i)=>{
   const mode=chosen.has(key)?'ai':'original'
   const row=$(input(key))?.closest('.quiz-pick')
   check(row&&$(pick(i,mode))?.closest('.quiz-pick')===row,'sidebar order '+i)
   check($(pick(i,mode)).getAttribute('aria-pressed')==='true','sidebar selection '+i)
   const ref=refs.get(key)[mode]
   const thumbnail=row.querySelector('.mini use')
   check(thumbnail&&stamp(thumbnail)===ref,'thumbnail source '+i)
   return ref
  })
  output(expected)
 }
 verify()
 const list=$('.quiz-sidebar'),paper=$('.quiz-paper')
 const sameTop=(node,y)=>Math.abs(node.scrollTop-y)<1.1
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
 hit(pick(0,'ai'))
 chosen.add(order[0])
 await currentPaper(0)
 verify()
 hit(pick(0,'original'))
 chosen.delete(order[0])
 await currentPaper(0)
 verify()
 await snapshot('quiz-paper-first')

 hit('.quiz .more-trigger')
 hit('[data-do="shuffle"]')
 check(quiz.keys.join()!==order.join(),'shuffle ignored')
 verify()
 const removed=quiz.keys.find(key=>!chosen.has(key))
 hit(input(removed))
 check(quiz.keys.length===7&&!quiz.keys.includes(removed),'unchecked question retained')
 verify()
 hit(input(order[7]))
 check(quiz.keys.length===6&&!quiz.keys.includes(order[7]),'active question retained')
 verify()
 hit('[data-do="toggleAll"]')
 check(quiz.keys.length===8,'select all missing')
 hit('[data-do="toggleAll"]')
 check(!quiz.keys.length&&!$('#preview .sheet-figure,.quiz-marker')&&$('#print').disabled&&$('#pdfExport').disabled,'empty selection')
 await flush()
 check(!cloud&&rev===revision,'view or source switches touched cloud or archive')
 return 'OK'
}catch(e){
 return 'Quiz scroll '+String(e.message).slice(0,130)+' '+String(e.line||'')
}finally{
 shitiPreparePrint=sendPrint
 request=sendRequest
}
