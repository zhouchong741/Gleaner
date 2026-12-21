// Isolated SHITI_QA window only. Trap *all* requests and native calls during
// this test. No repository, actual files, storage switch or network required.
const originalFetch=window.fetch,originalSend=window.desktopSend
const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms))
const check=(ok,message)=>{if(!ok)throw Error(message)}
const until=async(test,label)=>{
 for(let i=0;i<130;i++){if(test())return;await wait(50)}
 throw Error(label)
}
const hit=selector=>{
 const el=$(selector)
 check(el&&!el.disabled&&el.getClientRects().length,'unavailable '+selector.slice(0,32))
 el.click()
}
const last={id:'1'.repeat(64),time:'2026-11-17T11:28:00Z',size:5242880,source:'当前资料库',compact:true}
const otherLibrary={...last,id:'2'.repeat(64),time:'2026-10-18T08:30:00Z',source:'其他资料库'}
const previous={...last,id:'3'.repeat(64),time:'2026-09-12T08:00:00Z'}
const state={configured:false,enabled:false,dirty:true,phase:'idle',message:'',error:'',nextAt:0,
 last:null,snapshots:null,restored:null}
const sent=[],changes=[],unexpected=[]
let fail=true
const badge=()=>$('#backupBadge')?.textContent
const idle=()=>!$('#backupNow').disabled
const toggle=()=>$('#backupToggle').getAttribute('aria-checked')
const released=()=>!$('#backupRefresh').disabled
const reply=value=>new Response(JSON.stringify(value),{headers:{'Content-Type':'application/json'}})
window.desktopSend=(name,fields)=>{if(name!=='keyStatus')sent.push({name,fields});return true}
window.fetch=async(url,options={})=>{
 const name=url.slice(apiRoot.length)
 const body=options.body?JSON.parse(options.body):null
 if(options.method==='POST')changes.push({name,body})
 switch(name){
  case 'backupStatus':
   if(state.phase==='history')state.snapshots=[state.last,otherLibrary]
   if(state.phase==='restore')state.restored={id:otherLibrary.id,key:'c'.repeat(32),path:'/mock/<em>new</em> & data'}
   if(state.phase==='backup'){
    if(fail){state.error='模拟错误 <i>一</i>';fail=false}
    else{state.last=last;state.dirty=false;state.message='备份已完成，旧备份未清理。可重新上传以重试。'}
   }
   state.phase='idle'
   break
  case 'backupToggle':
   state.enabled=body.enabled
   state.nextAt=state.enabled&&state.dirty?Date.now()+300000:0
   break
  case 'backupHistory':state.phase='history';state.message='';break
  case 'backupRestore':state.phase='restore';break
  case 'backupNow':state.error='';state.phase='backup';break
  default:unexpected.push(name);throw Error('unexpected call')
 }
 return reply(state)
}
try{
 check(!catalog.length&&!busy&&!dirty&&!saving,'requires an empty unmodified QA library')
 check(window.desktopSend===desktopSend&&originalSend!==desktopSend,'native call not trapped')
 desktopCommand('settings')
 await until(()=>badge()==='未配置','unconfigured')
 check(!idle()&&$('#backupToggle').disabled&&$('#backupHistory').disabled,'no unconfigured actions')
 state.configured=true
 state.last=previous
 state.summary={papers:2,pages:5,boxes:11,reviews:1,attachments:5}
 desktopCommand('home')
 desktopCommand('settings')
 await until(()=>badge()==='仅本地'&&idle(),'dirty')
 check(toggle()==='false'&&$('#backupPanel').textContent.includes('只保存在本机'),'automatic backup default')
 check($('#backupHistory').textContent==='恢复备份'&&$('#backupPanel').textContent.includes('每个资料库仅保留最新一份')&&
       $('#backupPanel').textContent.includes('通过校验后替换上一份'),'single backup policy')
 check($('#student')&&$('#keyState')&&$('[data-do="storageSettings"]'),'existing settings')
 check($('#backupPanel').scrollWidth<=$('#backupPanel').clientWidth+1,'panel overflow')
 hit('#backupToggle')
 check($('.backup-consent')&&!changes.length&&toggle()==='false','enable confirmation')
 hit('.backup-consent .modfoot [data-do="close"]')
 hit('#backupNow')
 check($('.backup-consent').textContent.includes('1.15.6')&&!changes.length,'manual confirmation')
 hit('.backup-consent .modfoot [data-do="close"]')
 check(!changes.length,'cancel uploads')
 hit('#backupNow')
 hit('.backup-consent .primary')
 await until(()=>badge()==='正在加密备份'&&!idle(),'busy')
 await until(()=>badge()==='操作失败'&&idle(),'error')
 check($('#backupLast').textContent.includes('2026-09-'),'previous backup survives failed upload')
 check(!$('#backupCounts').hidden&&$('#backupCounts').textContent.includes('11 道错题 · 1 条核对记录'),'verified counts')
 check(!$('#backupPanel [data-backup-message] i')&&$('#backupPanel').textContent.includes('<i>一</i>'),'unsafe error')
 hit('#backupNow')
 hit('.backup-consent .primary')
 await until(()=>badge()==='已备份'&&idle(),'manual backup with automation off')
 check($('#backupLast').textContent.includes('精简备份'),'compact snapshot')
 check($('#backupLast').textContent.includes('5.0 MB')&&$('#backupLast').textContent.includes('2026-11-'),'latest snapshot')
 check($('#backupPanel').textContent.includes('旧备份未清理')&&$('#backupPanel').textContent.includes('重试'),'cleanup retry notice')
 hit('#backupHistory')
 await until(()=>released()&&$$('.backup-version').length===2,'two independent libraries')
 check($('#mod-title').textContent==='恢复备份'&&$('.backup-history').textContent.includes('每个资料库仅显示最新一份'),'restore policy')
 check($$('.backup-version strong').map(el=>el.textContent).join(',')==='当前资料库,其他资料库'&&
       !$('#backupList').textContent.includes('33333333'),'one verified snapshot per library')
 check($('#backupList').textContent.includes('其他资料库')&&$('#backupList').textContent.includes('22222222'),'source and ID')
 hit('#backupRefresh')
 await until(released,'refresh')
 hit('.backup-version:last-child')
 check($('.backup-confirm').textContent.includes('逐一校验'),'compact restore')
 check(!changes.some(r=>r.name==='backupRestore')&&$('.backup-confirm').textContent.includes('保留当前资料'),'restore confirmation')
 hit('[data-do="backupBack"]')
 check(!sent.length&&!changes.some(r=>r.name==='backupRestore'),'cancel')
 hit('.backup-version:last-child')
 hit('.backup-confirm .primary')
 await until(()=>badge()==='正在下载并恢复','restore progress')
 await until(()=>released()&&$('.backup-history .backup-ready:not([hidden])'),'restore complete')
 check(!sent.length&&!$('.backup-ready em')&&$('.backup-history .backup-ready').textContent.includes('<em>new</em>'),'no automatic switch')
 check(changes.filter(r=>r.name==='backupRestore').length===1&&changes.at(-1).body.id===otherLibrary.id,'exact snapshot')
 hit('.backup-history .backup-ready button')
 await until(()=>sent.length===1&&idle(),'switch handoff')
 check(sent[0].name==='backupSwitch'&&JSON.stringify(sent[0].fields)===JSON.stringify({key:state.restored.key}),'switch ticket only')
 hit('.backup-history .modfoot button')
 state.dirty=true
 hit('#backupToggle')
 hit('.backup-consent .primary')
 await until(()=>toggle()==='true'&&idle(),'enable')
 check(badge()==='待备份'&&$('#backupPanel').textContent.includes('预计'),'automatic backup schedule')
 check(changes.filter(r=>r.name==='backupNow'||r.name==='backupToggle').every(r=>r.body.confirmed===true),'missing consent')
 hit('#backupToggle')
 await until(()=>idle()&&toggle()==='false','disable')
 check(badge()==='仅本地'&&!$('#backupPanel').textContent.includes('预计'),'no schedule after disable')
 check(!unexpected.length&&changes.map(r=>r.name).join(',')==='backupNow,backupNow,backupHistory,backupHistory,backupRestore,backupToggle,backupToggle','unexpected request')
 return 'OK'
}catch(error){return ('Backup '+error.message).slice(0,115)}
finally{
 desktopCommand('home')
 window.fetch=originalFetch
 window.desktopSend=originalSend
}
