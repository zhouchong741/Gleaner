// SHITI_QA only. Use teacher-fixture.py and source-check.zsh's PDF substitution.
// Compare what the preview renders to the exact SVG passed to the print bridge.
const check=(ok,why)=>{if(!ok)throw Error(why)}
const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms))
const until=async (test,why)=>{
 for(let i=0;i<200;i++){if(test())return;await pause(50)}
 throw Error(why)
}
const snap=async name=>{await pause(300);desktopSend('snapshot',{name});await pause(250)}
const preview='.practice-preview '
const globalMode=mode=>preview+'.mix-global [data-mode="'+mode+'"]'
const perItem=(i,mode)=>preview+'[data-mix-index="'+i+'"] [data-mode="'+mode+'"]'
const hit=selector=>{
 const button=$(selector)
 check(button&&!button.disabled&&button.getClientRects().length,'unavailable '+selector)
 button.click()
}
const paper=node=>Array.from(node.querySelectorAll('.sheet-page'),page=>
 Array.from(page.querySelectorAll('.sheet-figure use'),use=>({
  layer:use.getAttribute('href'),rect:use.closest('svg').getAttribute('viewBox')
 })))
const visible=()=>paper($(preview+'.print-preview'))
const modes=pages=>pages.flat().map(cell=>cell.layer?.startsWith('#teacherSheet')?'O':'A').join('')
const sendPrint=shitiPreparePrint,sendRequest=request,jobs=[]
const output=async expected=>{
 await until(()=>$(preview+'.print-preview')&&modes(visible())===expected,'preview '+expected)
 const screen=visible()
 check(screen.flat().every(c=>c.layer&&document.getElementById(c.layer.slice(1))&&
  !c.layer.includes('markedSheet')),'missing or marked layer')
 for(const [pdf,send] of [
  [true,()=>hit(preview+'.modfoot .output-pdf')],
  [false,()=>hit(preview+'.modfoot .output-print')],
  [true,()=>desktopCommand('pdf')],
  [false,()=>desktopCommand('print')]
 ]){
  const n=jobs.length
  await send()
  $('.print-check [data-do="continueOutput"]')?.click()
  await until(()=>jobs.length>n,'missing job '+expected)
  const job=jobs[n]
  check(jobs.length===n+1&&job.pdf===pdf,'wrong output type or duplicate job')
  check(JSON.stringify(job.paper)===JSON.stringify(screen),'output differs from preview '+expected)
 }
 return screen.flat()
}
try{
 // Four full-width crops, including a large diagram and a real instruction.
 const sample=[243,97,104,144].map((h,i)=>({pid:'sample',part:1,x:5,y:10,w:870,h,
  title:'练习',instruction:i===3?'选择题。（填序号）':'请完成下列题目。'}))
 const layout=document.createElement('div')
 layout.innerHTML=originalSheets(sample)
 check(layout.querySelectorAll('.sheet-page').length===1,'compact A4')
 check(layout.textContent.includes('填序号')&&!layout.textContent.includes('请完成下列题目'),'printed instructions')
 const rows=Array.from(layout.querySelectorAll('.sheet-figure'))
 check(rows.length===4,'lost question')
 let end
 for(const f of rows){
  const y=f.parentNode.parentNode.transform.baseVal.getItem(0).matrix.f
  if(end!=null)check(y-end>0&&y-end<=26,'stretched row or overlap')
  end=y+f.y.baseVal.value+f.height.baseVal.value
 }
 check(end<1291,'footer collision')
 layout.innerHTML=originalSheets([...sample,...sample])
 check(layout.querySelectorAll('.sheet-page').length===2,'multiple A4 pages')
 check(Array.from(layout.querySelectorAll('[data-question]'),q=>q.dataset.question).join()==='1,2,3,4,5,6,7,8','order')
 const trim=originalPrintTrim({w:868,y:154,h:68},1000,[[7,157],[178,199],[220,242]])
 check(trim?.y===172&&trim.h===33,'neighbor remnants')
 check(!originalPrintTrim({w:868,y:154,h:68},1000,[[7,172],[180,200]]),'split table')
 check(!originalPrintTrim({w:350,y:154,h:68},1000,[[178,199]]),'other column')
 const start=examGroups()[0]
 check(catalog.length===4&&start?.length===4&&start.every(p=>
  p.title==='二年级数学单元练习（合成样例）'&&!p.teacher&&draft(p)?.length===2
 ),'need a fresh teacher fixture')
 const pdf=Uint8Array.from(atob('__A4__'),c=>c.charCodeAt(0))
 const blocked=[]
 request=async (path,...args)=>{
  if(['matchPDF','recognize','recognizeGroup'].includes(path)){
   blocked.push(path)
   throw Error('cloud request attempted')
  }
  return sendRequest(path,...args)
 }
 shitiPreparePrint=async (boxes,options,pdf)=>{
  const html=document.createElement('template')
  html.innerHTML=printMarkup(boxes,options)
  jobs.push({pdf,paper:paper(html.content)})
 }
 // Each page reuses the same local keys. Page 2 is intentionally empty.
 for(const p of start){
  const boxes=p.part===2?[]:draft(p).map(b=>({...b,ok:true}))
  Object.assign(state(p),{boxes,draft:null})
 }
 invalidateSelections()
 save()
 await flush()
 const archive=async ()=>{
  await flush()
  const saved=await request('library')
  return JSON.stringify([saved.rev,saved.data.pages,data.pages])
 }
 const initial=await archive()
 await practicePreview(start[0])
 check($(globalMode('original'))?.disabled,'original enabled without PDF')
 await output('AAAAAA')
 check(await archive()===initial,'AI-only preview changed archive')
 closeDialog()

 const mappings=start.map(p=>({id:p.id,sha:p.body,number:p.part,half:'full',rotation:0}))
 await perform('linkPDF',{id:start[0].id,mappings},pdf)
 await until(()=>$('#editor')?.contentDocument?.querySelector('#cards .card')&&editorWindow().setComparison,'editor')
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
 const before=await archive()
 await showSourceReport(result)
 const original=await output('OOOOOO')
 check(result.pages.every(p=>$('#teacherSheet'+p.id+' image')?.getAttribute('href')===fileURL(findPage(p.id),'aligned.png')),'missing on-demand teacher layer')
 check(original.map(c=>c.layer).join()===result.pages.flatMap(p=>p.items.map(q=>'#teacherSheet'+q.pid)).join(),'original order')
 hit(globalMode('ai'))
 const ai=await output('AAAAAA')
 hit(perItem(2,'original'))
 const mixed=await output('AAOAAA')
 check(mixed.every((c,i)=>JSON.stringify(c)===JSON.stringify((i===2?original:ai)[i])),'per-item layer or crop drift')
 await snap('mixed-output')
 hit(globalMode('original'))
 check(JSON.stringify(await output('OOOOOO'))===JSON.stringify(original),'original crops not restored')
 closeDialog()

 const partial=clone(result)
 const missing=partial.pages[1].items[1]
 missing.matched=false
 for(const k of ['x','y','w','h'])delete missing[k]
 await showSourceReport(partial)
 const fallback=await output('OOOOOO')
 check(!$(perItem(3,'original')).disabled,'unmatched original unavailable')
 const box=draft(selected[1])[1]
 check(fallback[3].rect===[box.x,box.y,box.w,box.h].join(' '),'unmatched original must use manual box')
 check($(preview+'[data-mix-index="3"] .mix-note')?.textContent.includes('核对'),'manual crop needs review hint')
 const panel=$('.mixed-preview'),n=jobs.length
 hit(preview+'.modfoot .output-print')
 check($('.print-check')&&jobs.length===n,'missing original warning')
 hit('[data-review-index="3"]')
 check($('#reviewChosen use').getAttribute('href')===fallback[3].layer,'wrong original in review')
 hit('.quiz-review .modhead [data-do="close"]')
 check($('.mixed-preview')===panel&&modes(visible())==='OOOOOO'&&jobs.length===n,'cancel lost preview')
 hit(preview+'.modfoot .output-pdf')
 hit('[data-review-index="3"]')
 hit('.quiz-review [data-do="useOther"]')
 if($('.quiz-review'))hit('.quiz-review [data-do="reviewBack"]')
 hit('.print-check [data-do="continueOutput"]')
 check($('.mixed-preview')===panel&&modes(visible())==='OOOAOO'&&jobs.length===n+1&&
  modes(jobs[n].paper)==='OOOAOO'&&jobs[n].pdf,'failed to resume mixed output')
 await snap('mixed-fallback')
 hit(globalMode('ai'))
 await output('AAAAAA')
 hit(globalMode('original'))
 await output('OOOOOO')
 check(await archive()===before,'switching or printing changed archive')
 check(!blocked.length,'cloud request attempted')
 return 'OK'
}catch(e){
 return 'Mixed check '+String(e.message).slice(0,135)+' '+String(e.line||'')
}finally{
 shitiPreparePrint=sendPrint
 request=sendRequest
}
