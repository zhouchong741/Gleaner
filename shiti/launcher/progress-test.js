// Run only in an empty SHITI_QA window. No request reaches a real AI job.
const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms))
const check=(ok,label)=>{if(!ok)throw Error(label)}
async function until(fn,label){
 for(let i=0;i<200;i++){
  if(fn())return
  await wait(50)
 }
 throw Error(label)
}
const originalFetch=window.fetch
const reply=value=>new Response(JSON.stringify(value),{headers:{'Content-Type':'application/json'}})
async function exercise(kind){
 const resume=kind==='matchPDF'
 const job=(resume?'b':'a').repeat(24),started=Date.now()-3000
 const page={id:'c'.repeat(20),sha:'d'.repeat(64)}
 const state={kind,job,started,status:'busy',message:'测试任务正在处理'}
 let submissions=0,reads=0,unexpected=0,finish=false
 window.fetch=async (url,options={})=>{
  if(!resume&&url===apiRoot+'recognize'&&options.method==='POST'){
   submissions++
   return reply({job})
  }
  if(url===apiRoot+'job/'+job&&(options.method||'GET')==='GET'){
   reads++
   if(reads===2)throw new TypeError('offline test')
   if(finish)return reply({...state,status:'error',message:'本地测试失败提示'})
   return reply(reads===1?state:{...state,message:'已恢复读取同一任务'})
  }
  // After a terminal recognition error, reload the persisted retry state.
  if(finish&&!resume&&url===apiRoot+'library'&&options.method==='POST')
   return reply({rev:0,data:{},library:[]})
  unexpected++
  throw Error('unexpected test request')
 }
 const pending=(resume?runSourceMatch(null,state):perform(kind,page)).catch(showError)
 await until(()=>$('#working')?.textContent.includes(state.message),kind+' initial progress')
 const panel=$('#working')
 panel.click()
 panel.querySelector('p').click()
 for(const key of ['Escape','Tab']){
  ;(document.activeElement||document).dispatchEvent(new KeyboardEvent('keydown',{key,bubbles:true,cancelable:true}))
 }
 const cancel=new Event('cancel',{cancelable:true})
 panel.dispatchEvent(cancel)
 if(panel.matches('dialog'))check(cancel.defaultPrevented&&panel.open,kind+' dialog cancel')
 check(panel.isConnected&&busy,kind+' dismissed')
 await perform('recognize',page)
 check((await desktopClose(false)).state==='busy',kind+' quit guard')
 await until(()=>reads>=3&&panel.textContent.includes('已恢复读取同一任务'),kind+' reconnect')
 check($('#working')===panel&&busy,kind+' lost progress')
 finish=true
 await until(()=>!busy&&!!$('#layer .dialog'),kind+' error dialog')
 await pending
 check(!$('#working')&&$('#layer .dialog').textContent.includes('本地测试失败提示'),kind+' error detail')
 $('#layer .shade').click()
 check($('#layer .dialog'),kind+' error dismissed by background')
 $('#layer .modfoot [data-do="close"]').click()
 check(!$('#layer .dialog')&&!busy,kind+' acknowledge')
 check(!unexpected&&submissions===(resume?0:1),kind+' duplicate or unexpected request')
}
try{
 check(!catalog.length&&!busy,'requires empty QA library')
 await exercise('recognize')
 await exercise('matchPDF')
 desktopCommand('scan')
 check(route==='scan'&&$('#uploadImage'),'navigation after error')
 return 'OK'
}catch(err){
 return ('Progress check - '+String(err?.message||'unknown')).slice(0,160).replace(/[A-Za-z0-9_-]{38,}/g,'[private]')
}finally{
 window.fetch=originalFetch
}
