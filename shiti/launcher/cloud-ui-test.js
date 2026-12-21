// SHITI_QA only. Every service and native request is intercepted.
const originalFetch=window.fetch,originalSend=window.desktopSend
const check=(ok,why)=>{if(!ok)throw Error(why)}
const until=async(test,why)=>{
 for(let i=0;i<90;i++){if(test())return;await new Promise(r=>setTimeout(r,50))}
 throw Error(why)
}
const hit=selector=>{
 const el=$(selector)
 check(el&&!el.disabled&&el.getClientRects().length,'missing '+selector)
 el.click()
}
const account=key=>hit('.backup-account [data-do="backupAccount:'+key+'"]')
const manage=()=>hit('#backupIdentity button')
const submit=()=>account('submit')
const closeBox=()=>hit('.backup-account .modhead [data-do="close"]')
const calls=[]
const fixture='test-only-'+Math.random().toString(36).slice(2)
const user='qa_account'
const state={configured:false,enabled:false,dirty:true,phase:'idle',nextAt:0,
 account:{available:true,username:'',legacy:false,destinationId:'test-destination'},last:null,error:'',message:''}
const devices={id:'current',devices:[
 {id:'current',device:'本机',createdAt:'2026-12-21T01:00:00Z'},
 {id:'other',device:'<b>设备</b>',createdAt:'2026-11-21T01:00:00Z'}]}
const reply=(data,status=200)=>new Response(JSON.stringify(data),{status,headers:{'Content-Type':'application/json'}})
const signedIn=()=>$('#backupIdentity')?.textContent.includes(user)&&!$('#backupNow')?.disabled
let failed=false
window.desktopSend=name=>{if(name!=='keyStatus')calls.push(name);return true}
window.fetch=async(url,opts={})=>{
 const name=url.slice(apiRoot.length)
 if(name==='backupStatus')return reply(state)
 calls.push(name)
 const body=JSON.parse(opts.body)
 if(opts.method!=='POST'||url.includes(fixture))failed=true
 if(name==='backupNow'){
  if(body.confirmed!==true||body.destinationId!==state.account.destinationId)failed=true
  return reply(state)
 }
 if(name==='cloudDevices'||name==='cloudRevoke'){
  if(name==='cloudRevoke'){
   if(body.id!=='other')failed=true
   devices.devices.pop()
  }
  return reply(devices)
 }
 if(name==='cloudLogin'){
  if(body.password!==fixture)return reply({error:'<i>请核对账号</i>'},401)
  if(body.username!==user)failed=true
  state.account.username=body.username
  state.configured=true
 }else if(['cloudChange','cloudReset','cloudLogout'].includes(name)){
  if(name==='cloudChange'&&(body.password!==fixture||body.newPassword!==fixture+'x'))failed=true
  if(name==='cloudReset'&&(body.username!==user||body.recovery!==fixture||body.newPassword!==fixture+'y'))failed=true
  state.account.username=''
  state.configured=state.account.legacy
 }else{
  failed=true
  throw Error('unexpected operation')
 }
 return reply(state)
}
try{
 check(!catalog.length&&!busy&&!dirty&&!saving,'empty isolated library required')
 desktopCommand('settings')
 await until(()=>$('#backupBadge')?.textContent==='未登录','login entry')
 check(!$('#backupNow').getClientRects().length&&!$('#backupPanel').textContent.includes('注册'),'signup or upload')
 hit('#backupLogin')
 check($('#cloudPassword').type==='password','password field')
 $('#cloudUsername').value='bad name'
 submit()
 check(!calls.length&&$('#backupAccountNotice').textContent,'invalid username')
 $('#cloudUsername').value=user
 $('#cloudPassword').value=fixture+'invalid'
 submit()
 await until(()=>$('#backupAccountNotice').textContent.includes('请核对'),'login failure')
 check(!$('#backupAccountNotice i')&&!$('#cloudPassword').value,'unsafe error or retained password')
 $('#cloudPassword').value=fixture
 $('#cloudPassword').dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}))
 await until(signedIn,'login')
 check(!$('.backup-account')&&!$('#backupHistory').disabled&&$('#backupToggle').getAttribute('aria-checked')==='false','restore or opt-in')
 check($('#backupPanel').scrollWidth<=$('#backupPanel').clientWidth+1,'account panel overflow')
 hit('#backupNow')
 check($('.backup-consent').textContent.includes(user),'missing upload destination')
 hit('.backup-consent .modfoot [data-do="close"]')
 check(!calls.includes('backupNow'),'upload before consent')
 hit('#backupNow')
 hit('.backup-consent .primary')
 await until(()=>calls.includes('backupNow')&&!$('#backupNow').disabled,'confirmed account upload')
 manage()
 account('devices')
 await until(()=>!!$('.backup-account [data-do="backupAccount:remove-1"]'),'device list')
 check(!$('.backup-account [data-do="backupAccount:remove-0"]')&&!$('.backup-account b'),'self removal or unsafe device name')
 account('remove-1')
 check(!calls.includes('cloudRevoke')&&!$('.backup-account b'),'premature revoke')
 submit()
 await until(()=>$('#mod-title').textContent==='登录设备'&&$$('.backup-account .settings-row').length===1,'device revoke')
 account('manage')
 account('change')
 $('#cloudPassword').value=fixture
 $('#cloudNew').value=fixture+'x'
 $('#cloudRepeat').value='different'
 submit()
 check(!calls.includes('cloudChange')&&$('#backupAccountNotice').textContent.includes('不一致'),'password mismatch')
 $('#cloudRepeat').value=fixture+'x'
 submit()
 await until(()=>!!$('#cloudUsername'),'login after change')
 check(!$('#cloudPassword').value&&$('#cloudUsername').value===user,'password retained')
 account('reset')
 check($('#cloudRecovery').type==='password'&&$('#cloudUsername').value===user,'reset entry')
 $('#cloudRecovery').value=fixture
 $('#cloudNew').value=$('#cloudRepeat').value=fixture+'y'
 submit()
 await until(()=>!!$('#cloudPassword'),'login after reset')
 closeBox()
 state.account.legacy=state.configured=true
 desktopCommand('home')
 desktopCommand('settings')
 await until(()=>$('#backupIdentity').textContent.includes('旧版'),'legacy connection')
 manage()
 check($('.backup-account').textContent.includes('相互独立'),'legacy warning')
 $('#cloudUsername').value=user
 $('#cloudPassword').value=fixture
 submit()
 await until(signedIn,'legacy to cloud login')
 manage()
 account('logout')
 check(!calls.includes('cloudLogout'),'premature logout')
 submit()
 await until(()=>!$('.backup-account')&&$('#backupIdentity').textContent.includes('旧版'),'return to legacy')
 check(!failed&&!dirty&&!document.body.innerHTML.includes(fixture),'payload or state')
 check(calls.join(',')==='cloudLogin,cloudLogin,backupNow,cloudDevices,cloudRevoke,cloudChange,cloudReset,cloudLogin,cloudLogout','unexpected operation')
 return 'OK'
}catch(e){return ('Cloud '+e.message).slice(0,115)}
finally{
 desktopCommand('home')
 window.fetch=originalFetch
 window.desktopSend=originalSend
}
