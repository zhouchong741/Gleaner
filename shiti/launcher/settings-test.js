// Only run in the QA bundle with a disposable copied fixture.
const wait=ms=>new Promise(r=>setTimeout(r,ms))
const check=(ok,what)=>{if(!ok)throw Error(what)}
async function until(fn,what) {
 for(let step=0;step<105;step++){
  if(fn())return
  await wait(100)
 }
 throw Error(what)
}
const hit=selector=>{const b=document.querySelector(selector);check(b&&!b.disabled,selector);b.click()}
const shot=async name=>{await wait(360);desktopSend('snapshot',{name});await wait(260)}
try{
 check(catalog.length>0,'fixture missing')
 data.name='同学'
 desktopCommand('settings')
 const status=()=>document.querySelector('#keyState')?.textContent
 await until(()=>status()==='未设置','initial key status')
 check(document.querySelector('#keyDelete').hidden,'no deletion on initial')
 await shot('settings')
 hit('#keyEdit')
 await until(()=>status()==='已保存','secure field save')
 check(!document.querySelector('#keyDelete').hidden,'can delete')
 check(document.querySelector('#keyEdit').textContent==='更换 API Key','can change')
 await shot('saved')
 hit('#keyEdit')
 await wait(1600)
 check(status()==='已保存','replace')
 hit('#keyDelete')
 await until(()=>status()==='未设置','secure deletion')
 check(document.querySelector('#keyDelete').hidden,'deletion confirmed')
 desktopCommand('quiz')
 desktopCommand('papers')
 const exams=examGroups().map(pages=>({
  group:pages[0].group,title:pages[0].title,ids:pages.map(p=>p.id),wrong:examCount(pages)
 }))
 const pageKeys=()=>JSON.stringify(catalog.map(p=>[p.id,p.group,p.part]).sort())
 const wrongKeys=()=>JSON.stringify(checked().map(b=>b.key).sort())
 const originalPages=pageKeys(),originalWrong=wrongKeys()
 const historyButton='[data-do="deletedPapers"]'
 const openHistory=()=>{
  check($(historyButton)?.getClientRects().length,'history entry hidden')
  hit(historyButton)
  check($('.deleted-dialog')?.textContent.includes('历史已删除'),'history dialog')
 }
 const cardSelector=exam=>'#papersList [data-exam="'+exam.ids[0]+'"]'
 const askDelete=(exam=exams[0])=>{
  hit(cardSelector(exam)+' .more-trigger')
  hit(cardSelector(exam)+' .paper-remove')
 }
 const n=catalog.length, original=rev
 await shot('list')
 askDelete()
 check($('.trash-dialog').textContent.includes(exams[0].title),'confirm name')
 check($('.trash-dialog').textContent.includes('共 '+exams[0].ids.length+' 页'),'confirm count')
 check($('.trash-dialog').textContent.includes('历史已删除'),'confirm recovery instructions')
 check(document.activeElement.id==='keepPaper','safe keyboard default')
 await shot('confirm')
 hit('#keepPaper')
 check((await request('library')).library.length===n&&rev===original,'cancel preserved')
 askDelete()
 document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}))
 check(!document.querySelector('.dialog')&&rev===original,'escape preserved')
 let expectedRev=original
 for(const [i,exam] of exams.entries()){
  const remaining=catalog.length-exam.ids.length
  askDelete(exam)
  hit('#confirmRemovePaper')
  await until(()=>!busy,'delete response')
  check(!$('.dialog'),'unexpected error after delete')
  check(catalog.length===remaining&&!catalog.some(p=>p.group===exam.group),'removed intended group')
  expectedRev++
  check(rev===expectedRev,'delete revision')
  const disk=await request('library')
  check(disk.rev===rev&&disk.library.length===remaining&&disk.deleted.length===i+1,'delete persisted')
  const row=disk.deleted.find(d=>d.group===exam.group)
  check(row&&row.title===exam.title&&row.count===exam.ids.length&&row.wrong===exam.wrong&&
   Number.isFinite(Date.parse(row.deletedAt)),'deleted summary')
  check(quiz.keys.every(k=>get(k)),'no stale quiz picks')
  if(!i)await shot('after')
 }
 // Rebuild the empty catalog from disk before using the only remaining recovery entry.
 loadLibrary(await request('library'))
 desktopCommand('papers')
 check(!catalog.length&&!checked().length&&$('#papersList .empty'),'empty active list')
 desktopCommand('help')
 check($('.help-steps')?.textContent.includes('历史已删除'),'help recovery instructions')
 hit('.modhead [data-do="close"]')
 await shot('empty')
 for(const [i,exam] of exams.entries()){
  if(i){
   $('#paperSearch').value='QA-no-matching-exams'
   $('#paperSearch').dispatchEvent(new Event('input',{bubbles:true}))
   check(!$('#papersList .exam-card'),'search hides active exams')
  }
  openHistory()
  check($$('.deleted-dialog .deleted-paper').length===exams.length-i,'history count')
  const selector='.deleted-dialog [data-do="restorePaper:'+exam.group+'"]'
  check($(selector)?.closest('.deleted-paper')?.textContent.includes(exam.title),'restore target')
  if(!i)await shot('deleted')
  hit(selector)
  await until(()=>!busy,'restore response')
  expectedRev++
  check(!$('.dialog')&&route==='papers'&&rev===expectedRev,'restore revision and return')
  check($('#paperSearch').value==='','restore clears search')
  const card=$(cardSelector(exam))
  check(card?.querySelector('.exam-toggle')?.getAttribute('aria-expanded')==='true'&&
   card.querySelectorAll('.film-item').length===exam.ids.length,'restored exam expanded')
  const disk=await request('library')
  check(disk.rev===rev&&!disk.deleted.some(d=>d.group===exam.group),'restore persisted')
  loadLibrary(disk)
  const pages=examPages(findPage(exam.ids[0]))
  check(pages.map(p=>p.id).join()===exam.ids.join()&&examCount(pages)===exam.wrong,'restored pages and wrong count')
  desktopCommand('papers')
 }
 check(pageKeys()===originalPages&&wrongKeys()===originalWrong,'reloaded pages and wrong records')
 await shot('restored')
 openHistory()
 check($('.deleted-dialog .empty')?.textContent.includes('暂无已删除的试卷')&&
  !$('.deleted-dialog .deleted-paper'),'empty history')
 hit('.modhead [data-do="close"]')
 for(const route of ['home','book','quiz','date','chart','settings'])desktopCommand(route)
 return 'OK'
}catch(e){return String(e.message||'failed').slice(0,60)}
