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
 const group=catalog[0].group
 const pageCount=catalog.filter(p=>p.group===group).length
 const n=catalog.length, original=rev
 await shot('list')
 hit('#papersList .more-trigger')
 hit('.paper-remove')
 check(document.querySelector('.trash-dialog').textContent.includes(catalog[0].title),'confirm name')
 check(document.querySelector('.trash-dialog').textContent.includes('共 '+pageCount+' 页'),'confirm count')
 check(document.activeElement.id==='keepPaper','safe keyboard default')
 await shot('confirm')
 hit('#keepPaper')
 check((await request('library')).library.length===n&&rev===original,'cancel preserved')
 hit('#papersList .more-trigger')
 hit('.paper-remove')
 document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}))
 check(!document.querySelector('.dialog')&&rev===original,'escape preserved')
 hit('#papersList .more-trigger')
 hit('.paper-remove')
 hit('#confirmRemovePaper')
 await until(()=>!busy,'delete response')
 check(!document.querySelector('.dialog'),'unexpected error after delete')
 check(catalog.length===n-pageCount && !catalog.some(p=>p.group===group),'removed intended group')
 check(rev===original+1,'revision')
 check((await request('library')).library.length===n-pageCount,'disk persisted')
 check(quiz.keys.every(k=>get(k)),'no stale quiz picks')
 await shot('after')
 for(const route of ['home','book','quiz','date','chart','settings'])desktopCommand(route)
 return 'OK'
}catch(e){return String(e.message||'failed').slice(0,60)}
