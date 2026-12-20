// SHITI_QA only. Use teacher-fixture.py with the same PDF substitution as source-test.js.
// Real local registration, synthetic matches. Intercept output before the native print bridge.
const check=(ok,label)=>{if(!ok)throw Error(label)}
const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms))
const until=async (fn,label)=>{
 for(let i=0;i<200;i++){if(fn())return;await wait(50)}
 throw Error(label)
}
const hit=selector=>{
 const b=$(selector)
 check(b&&!b.disabled&&b.getClientRects().length,selector)
 b.click()
}
const loaded=()=>$('#editor')?.contentDocument?.querySelector('#cards .card')&&editorWindow().setComparison
const shot=async name=>{await wait(350);desktopSend('snapshot',{name});await wait(240)}
const originalPrint=shitiPreparePrint
const output=[]
try{
 const start=examGroups()[0]
 check(catalog.length===4&&start?.length===4&&start.every(p=>
  p.title==='二年级数学单元练习（合成样例）'&&!p.teacher&&draft(p)?.length===2
 ),'need a fresh teacher fixture')
 const pdf=Uint8Array.from(atob('__A4__'),c=>c.charCodeAt(0))
 shitiPreparePrint=async (items,options,pdf)=>{output.push(clone({items,options,pdf}))}
 // An empty second page must not lose the questions that follow it.
 for(const p of start){
  const boxes=p.part===2?[]:draft(p).map(b=>({...b,ok:true}))
  Object.assign(state(p),{boxes,draft:null})
 }
 invalidateSelections()
 save()
 const mappings=start.map(p=>({id:p.id,sha:p.body,number:p.part,half:'full',rotation:0}))
 await perform('linkPDF',{id:start[0].id,mappings},pdf)
 await until(loaded,'editor')
 const pages=examPages(current)
 check(pages.every(p=>p.teacher?.reliable&&!$('#teacherSheet'+p.id)),'bad registration or eager teacher fetch')
 const selected=pages.filter(p=>draft(p).length)
 const result={id:selected[0].id,pages:selected.map(p=>({
  id:p.id,version:p.teacher.version,part:p.part,model:'offline',usage:{},elapsed:0,
  items:draft(p).map(({key,x,y,w,h},i)=>({
   key,pid:p.id,part:p.part,matched:true,title:'练习 '+(i+1),instruction:'',note:'',
   x:x+1,y:y+1,w:w-2,h:h-2
  }))
 }))}
 const expected=result.pages.flatMap(p=>p.items)
 check(expected.length===6&&current.id===selected[0].id,'unexpected exercise set')
 const fingerprint=list=>JSON.stringify(list.map(b=>[b.pid,b.x,b.y,b.w,b.h]))
 const exercise=async (scope,target)=>{
  const save=scope+' [data-do^="export'+target+':"]'
  const print=scope+' [data-do^="print'+target+':"]'
  for(const [selector,label] of [[save,'导出 PDF'],[print,'直接打印']]){
   const b=$(selector)
   check(b&&!b.closest('.more-list')&&b.textContent.includes(label),target+' '+label)
  }
  for(const [pdf,send] of [[true,()=>hit(save)],[false,()=>hit(print)],
                          [true,()=>desktopCommand('pdf')],[false,()=>desktopCommand('print')]]){
   const n=output.length
   await send()
   $('.print-check [data-do="continueOutput"]')?.click()
   const label=target+(pdf?' PDF':' print')
   await until(()=>output.length>n,label+' missing')
   const job=output[n]
   check(output.length===n+1&&job.pdf===pdf,label+' type or duplicate')
   check(job.options.originalOnly&&fingerprint(job.items)===fingerprint(expected),label+' wrong crops')
  }
 }
 const foot='.source-report .modfoot',more=foot+' .more-trigger'
 const apply=foot+' .more-list [data-do^="applySource:"]'
 await showSourceReport(result)
 await shot('output-report')
 hit(more)
 check($(more).getAttribute('aria-expanded')==='true'&&$(apply)?.getClientRects().length,'apply menu')
 await shot('output-more')
 document.activeElement.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true,cancelable:true}))
 check($(more)?.getAttribute('aria-expanded')==='false'&&!$(apply).getClientRects().length,'Escape closed report or left menu open')
 await exercise(foot,'Source')
 check(selected.every(p=>selectedTeacher(p)&&!state(p).teacher&&!state(p).originalRun),'printing should use originals without adopting matched crops')
 const layers=$$('.source-report .print-preview .sheet-page use').map(n=>n.getAttribute('href'))
 check(result.pages.every(p=>$('#teacherSheet'+p.id+' image')?.getAttribute('href')===fileURL(findPage(p.id),'aligned.png')),'missing on-demand teacher layer')
 check(layers.join()===expected.map(b=>'#teacherSheet'+b.pid).join(),'original page order')
 const oldFrame=$('#editor')
 hit(more)
 hit(apply)
 await until(()=>oldFrame!==$('#editor')&&loaded()&&!$('.dialog'),'apply result')
 check(selected.every(p=>selectedTeacher(p)&&state(p).originalRun),'not applied')
 await shot('output-editor')
 await exercise('.proof-actions','Exam')
 help()
 await desktopCommand('print')
 await desktopCommand('pdf')
 check(output.length===8,'shortcut leaked through help')
 closeDialog()
 const page=state(current)
 page.draft=clone(page.boxes)
 page.draft[0].x+=1
 check(fingerprint(examPlan(current).boxes)===fingerprint(expected.slice(1)),'stale original after edit')
 page.draft=null
 await showSourceReport(result)
 hit(more)
 check($(foot+' .more-list [data-do^="undoSource:"]')?.getClientRects().length,'undo menu')
 check(output.length===8,'extra output')
 return 'OK'
}catch(e){
 return 'Output check '+String(e.message).slice(0,135)+' '+String(e.line||'')
}finally{
 shitiPreparePrint=originalPrint
}
