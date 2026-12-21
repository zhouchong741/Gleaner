// The local service owns all backup settings. Never put them in the library
// being backed up or pass a user-supplied path to the native storage picker.
const backupUI=(()=>{
 const phases={backup:'正在加密备份',history:'正在读取备份列表',restore:'正在下载并恢复',retention:'正在清理旧备份'}
 let status=null,pending='',readError='',actionError='',timer,sequence=0
 const visible=()=>$('#backupPanel')||$('#backupList')
 const running=()=>!!pending||!!(status&&status.phase!=='idle')
 const canRun=()=>status?.configured&&!running()&&!readError
 const account=()=>status?.account
 const username=()=>account()?.username||''
 const destination=()=>username()?'云端账号 '+username():account()?.legacy?'旧版备份库':''
 const versions=()=>Array.isArray(status?.snapshots)?status.snapshots.filter(s=>/^[a-f0-9]{64}$/.test(s?.id)):[]
 const date=value=>{
  const d=new Date(value)
  return isNaN(d)?'时间未知':d.getFullYear()+'-'+pad(d.getMonth()+1)+'-'+pad(d.getDate())+' '+pad(d.getHours())+':'+pad(d.getMinutes())
 }
 const size=n=>{
  if(!Number.isFinite(n)||n<0)return '大小未知'
  const i=n<1024?0:Math.min(4,Math.floor(Math.log(n)/Math.log(1024)))
  return (n/1024**i).toFixed(i?1:0)+' '+['B','KB','MB','GB','TB'][i]
 }
 function panel(){
  queueMicrotask(()=>{paint();poll()})
  return `<section class="panel row backup-panel" id="backupPanel" aria-labelledby="backupTitle">
   <span class="tile purple">${icon('clock',24)}</span>
   <div class="backup-copy">
    <div class="row"><h3 id="backupTitle">备份与恢复</h3><span id="backupBadge" class="tag">正在读取</span></div>
    <div class="row" id="backupIdentity" hidden><span></span>${btn('backupAccount','','','link')}</div>
    <p id="backupLast"></p><p id="backupCounts" hidden></p>
    <p id="backupPolicy">每个资料库仅保留最新一份。新备份通过校验后替换上一份。</p>
   </div>
   ${btn('backupAccount','登录云端','','primary','id="backupLogin" hidden')}
   <div class="row backup-actions">
    <button id="backupToggle" data-do="backupToggle" role="switch" aria-checked="false" disabled>自动云端备份<i></i></button>
    ${btn('backupHistory','恢复备份','','','id="backupHistory" disabled')}
    ${btn('backupNow','上传备份','','primary','id="backupNow" disabled')}
   </div>
   ${feedback()}
  </section>`
 }
 function feedback(){
  return `<div class="backup-feedback" role="status">
   <p data-backup-message></p>
   <div class="backup-ready" hidden><p></p>${btn('backupSwitch','切换到恢复的资料库','folder','soft')}</div>
  </div>`
 }
 function describe(){
  if(readError)return ['读取失败',readError,'orange']
  if(!status)return ['正在读取','']
  const {configured,enabled,phase,dirty,last,error,message,nextAt}=status
  const when=enabled&&nextAt>Date.now()?date(nextAt):''
  if(account()?.available&&!configured&&!username())return [pending?'正在提交':'未登录',actionError||error||message]
  if(!configured)return ['未配置',message||error||'请先在这台 Mac 上配置备份位置和凭据。']
  if(pending)return ['正在提交','']
  if(actionError)return ['操作失败',actionError,'orange']
  if(phase!=='idle')return [phases[phase]||'处理中',message,'purple']
  if(error)return ['操作失败',error+(when?'　预计 '+when+' 重试。':''),'orange']
  if(dirty&&!enabled)return ['仅本地','当前改动只保存在本机，点击「上传备份」并确认后才会上传。']
  if(dirty)return ['待备份',when?'预计 '+when+' 自动备份。':'有新改动等待备份。','purple']
  if(!last)return ['尚未备份',message]
  return ['已备份',message,'green']
 }
 function text(el,value){
  if(el.textContent!==(value||''))el.textContent=value||''
 }
 function paint(){
  if(!visible())return
  const [label,note,color='']=describe()
  const last=status?.last,ready=status?.restored
  if($('#backupPanel')){
   const login=account()?.available&&!username()&&!status.configured&&!readError
   $('#backupLogin').hidden=!login
   $('#backupIdentity').hidden=!account()?.available||login
   text($('#backupIdentity span'),destination())
   text($('#backupIdentity button'),username()?'管理账号':'登录云端')
   $('#backupIdentity button').disabled=$('#backupLogin').disabled=running()||!!readError
   $('.backup-actions').hidden=$('#backupPolicy').hidden=!!login
   text($('#backupBadge'),label)
   $('#backupBadge').className='tag '+color
   text($('#backupLast'),login?'登录后可恢复云端备份。资料默认保存在本机。':last?'最近备份　'+date(last.time)+' · '+size(last.size)+(last.compact?' · 精简备份':''):'上传前会加密试卷和错题记录')
   const counts=last&&status.summary
   $('#backupCounts').hidden=!counts
   text($('#backupCounts'),counts?counts.papers+' 份试卷 · '+counts.pages+' 页 · '+counts.boxes+' 道错题 · '+counts.reviews+' 条核对记录 · '+counts.attachments+' 页原卷':'')
   $('#backupToggle').setAttribute('aria-checked',String(status?.enabled===true))
   $('#backupToggle').disabled=$('#backupHistory').disabled=!canRun()
   $('#backupNow').disabled=pending!==''||(!readError&&!canRun())
   text($('#backupNow'),readError?'重新读取':status?.error||actionError?'重新上传':'上传备份')
  }
  if($('.backup-confirm')){
   const button=$('.backup-confirm .primary')
   const id=button.dataset.do.split(':')[1]
   button.disabled=!canRun()||!versions().some(s=>s.id===id)
   text($('#backupConfirmNotice'),button.disabled?(readError||'备份状态已改变，请返回备份列表重新选择。'):'')
  }
  for(const el of $$('.backup-feedback')){
   const message=el.querySelector('[data-backup-message]')
   text(message,el.closest('.backup-history')&&running()?[label,note].filter(Boolean).join(' · '):note)
   message.classList.toggle('backup-error',color==='orange')
   const row=el.querySelector('.backup-ready')
   row.hidden=!ready||!/^[a-f0-9]{32}$/.test(ready.key)||status.phase==='restore'
   if(!row.hidden){
    text(row.querySelector('p'),'已恢复到新目录，当前资料库未切换。'+ready.path)
    row.querySelector('button').disabled=!canRun()
   }
  }
  const list=$('#backupList')
  if(!list)return
  $('#backupRefresh').disabled=running()&&!readError
  const items=versions()
  const html=items.map(s=>`<button type="button" class="backup-version" data-do="backupPick:${esc(s.id)}">
   <span><strong>${esc(s.source||'资料库')}</strong><small>${esc(date(s.time))} · ${esc(size(s.size))} · ${esc(s.id.slice(0,8))}</small></span>
   <span>恢复… ${icon('next',15)}</span></button>`).join('')||
   (running()||readError||actionError||status?.error?'':'<p>暂无可恢复的备份。</p>')
  // Polling must not replace a focused button or reset the scroll position.
  if(list.rendered!==html){list.innerHTML=html;list.rendered=html}
  for(const button of list.querySelectorAll('button'))button.disabled=!canRun()
 }
 function schedule(){
  clearTimeout(timer)
  if(visible())timer=setTimeout(poll,running()?1000:6000)
 }
 async function poll(){
  if(!visible()||pending)return
  const seq=++sequence
  try{
   const value=await request('backupStatus')
   if(seq!==sequence)return
   status=value
   readError=''
  }catch(e){
   if(seq===sequence)readError=e.message
  }finally{
   if(seq===sequence){paint();schedule()}
  }
 }
 const accountBtn=(key,label,style='link')=>btn('backupAccount:'+key,label,'',style)
 function accountDialog(title,body,buttons,submit){
  modal(title,body+'<p class="backup-error" id="backupAccountNotice" role="status"></p>',buttons,'small backup-account')
  const dialog=$('.backup-account')
  dialog.owner=username()
  dialog.confirm=submit
  return dialog
 }
 function manageAccount(){
  const row=(key,label)=>`<div class="settings-row">${label}${accountBtn(key,'查看'+icon('next',14))}</div>`
  accountDialog('管理云端账号',
   `<p class="block">当前账号　<strong>${esc(username())}</strong></p>
    ${row('devices','登录设备')}
    <div class="settings-row">账号密码${accountBtn('change','修改密码')}</div>
    <div class="settings-row">登录失效时可重新验证${accountBtn('login','重新登录')}</div>`,
   accountBtn('logout','退出登录','')+btn('close','完成','','primary'))
 }
 function accountForm(mode,user){
  const login=mode==='login',reset=mode==='reset'
  const title=login?'登录云端':reset?'重置密码':'修改密码'
  const detail=login?'请使用管理员创建的账号。登录不会上传本机资料。':
   reset?'请输入管理员提供的恢复密钥。重置后请使用新密码重新登录。':'修改成功后，请使用新密码重新登录。'
  const field=(id,label,placeholder='')=>`<label class="control">${label}<input id="${id}"
   type="${id==='cloudUsername'?'text':'password'}" autocomplete="off" autocapitalize="none"
   autocorrect="off" spellcheck="false" placeholder="${placeholder}" required></label>`
  const dialog=accountDialog(title,`<p>${detail}</p>
    ${login&&account().legacy&&!username()?'<p class="helper">旧版备份库和账号备份库相互独立。登录后仅访问账号备份库。</p>':''}
    ${mode==='change'?'<p>账号　'+esc(username())+'</p>':field('cloudUsername','用户名')}
    ${reset?field('cloudRecovery','恢复密钥'):field('cloudPassword',login?'密码':'当前密码')}
    ${login?'':field('cloudNew','新密码','12 至 128 个字符')+field('cloudRepeat','确认新密码')}
    ${login?accountBtn('reset','忘记密码？'):''}`,
   (reset?accountBtn('login','返回登录',''):btn('close','取消'))+accountBtn('submit',login?'登录':title,'primary'),
   ()=>{
    const fail=(field,message)=>{text($('#backupAccountNotice'),message);$(field).focus()}
    const params={}
    if(mode!=='change'){
     params.username=$('#cloudUsername').value.trim()
     if(!/^[a-z0-9_-]{3,32}$/.test(params.username))return fail('#cloudUsername','用户名需为 3 至 32 位小写字母、数字、下划线或短横线。')
    }
    if(reset){
     params.recovery=$('#cloudRecovery').value.trim()
     if(!params.recovery)return fail('#cloudRecovery','请输入恢复密钥。')
    }else{
     params.password=$('#cloudPassword').value
     if(!params.password)return fail('#cloudPassword','请输入密码。')
    }
    if(!login){
     params.newPassword=$('#cloudNew').value
     const count=Array.from(params.newPassword).length
     if(count<12||count>128)return fail('#cloudNew','新密码需为 12 至 128 个字符。')
     if(params.newPassword!==$('#cloudRepeat').value)return fail('#cloudRepeat','两次输入的密码不一致。')
    }
    return accountRequest(dialog,login?'cloudLogin':reset?'cloudReset':'cloudChange',params)
   })
  if($('#cloudUsername')){
   $('#cloudUsername').value=username()||user
   $('#cloudUsername').readOnly=!!username()
  }
  dialog.querySelector('input:not([readonly])').focus()
  dialog.addEventListener('keydown',e=>{
   if(e.target.matches('input')&&e.key==='Enter'&&!e.isComposing){
    e.preventDefault()
    dialog.querySelector('.primary').click()
   }
  })
 }
 function showDevices(result){
  const devices=result.devices
  const rows=devices.map((item,i)=>`<div class="settings-row">
   <div><strong>${esc(item.device||'设备')}</strong><p class="helper">登录时间　${esc(date(item.createdAt))}</p></div>
   ${item.id===result.id?'<span class="tag green">本机</span>':accountBtn('remove-'+i,'下线')}
  </div>`).join('')
  const dialog=accountDialog('登录设备',rows||'<p>暂无登录设备。</p>',accountBtn('manage','返回','')+btn('close','完成','','primary'))
  dialog.devices=devices
  dialog.current=result.id
 }
 function confirmAccountOp(device){
  const body=device?'将退出「'+esc(device.device||'设备')+'」的登录。该设备需重新登录才能访问云端备份。':
   '退出本机账号 '+esc(username())+'？本机资料和云端备份都会保留。'
  const dialog=accountDialog(device?'让这台设备下线？':'退出登录？','<p>'+body+'</p>',
   accountBtn(device?'devices':'manage','取消','')+accountBtn('submit',device?'确认下线':'确认退出','primary'),
   ()=>device?accountRequest(dialog,'cloudRevoke',{id:device.id}):accountRequest(dialog,'cloudLogout',{}))
  dialog.querySelector('.modfoot button').focus()
 }
 function accountAction(kind){
  if(!account()?.available||running())return
  if(!kind)return username()?manageAccount():accountForm('login','')
  const dialog=$('.backup-account')
  if(!dialog||dialog.owner!==username())return
  if(kind==='submit')return dialog.confirm?.()
  if(kind==='login'||kind==='reset')return accountForm(kind,$('#cloudUsername')?.value||'')
  if(!username())return
  if(kind==='manage')return manageAccount()
  if(kind==='change')return accountForm('change')
  if(kind==='logout')return confirmAccountOp()
  if(kind==='devices')return accountRequest(dialog,'cloudDevices',{})
  if(/^remove-\d+$/.test(kind)){
   const device=dialog.devices?.[Number(kind.slice(7))]
   if(device?.id&&device.id!==dialog.current)return confirmAccountOp(device)
  }
 }
 async function accountRequest(dialog,op,params){
  sequence++
  clearTimeout(timer)
  pending=op
  actionError=''
  paint()
  const controls=Array.from(dialog.querySelectorAll('input,button:not([data-do="close"])'))
  for(const el of controls){
   if(el.type==='password')el.value=''
   el.disabled=true
  }
  const notice=dialog.querySelector('#backupAccountNotice')
  text(notice,op==='cloudDevices'?'正在读取设备…':'正在提交…')
  notice.classList.remove('backup-error')
  try{
   const result=await request(op,params)
   if(op==='cloudDevices'||op==='cloudRevoke'){
    if(dialog.isConnected)showDevices(result)
    return
   }
   status=result
   if(dialog.isConnected){
    closeDialog()
    if(op==='cloudChange'||op==='cloudReset')accountForm('login',params.username||dialog.owner)
   }
   toast(op==='cloudLogin'?'登录成功，点击「恢复备份」可查看云端资料。':op==='cloudLogout'?'已退出云端账号':'密码已更新，请重新登录。')
  }catch(error){
   if(dialog.isConnected){
    notice.classList.add('backup-error')
    text(notice,error.message)
    for(const el of controls)el.disabled=false
    dialog.querySelector('input[type="password"]')?.focus()
   }else toast(error.message)
  }finally{
   pending=''
   paint()
   schedule()
  }
 }
 function history(){
  modal('恢复备份',`<div class="splitrow"><p>请选择来源。每个资料库仅显示最新一份已通过校验的备份。</p>
   ${btn('backupRefresh','刷新','reset','link','id="backupRefresh"')}</div>
   ${feedback()}<div id="backupList"></div>`,
   btn('close','关闭'),'backup-history')
  paint()
 }
 function confirmRestore(item){
  modal('恢复到新目录？',`<h4>${esc(date(item.time))} · ${esc(size(item.size))}</h4>
   <p>${esc(item.source||'资料库')} · 备份编号 ${esc(item.id.slice(0,8))}</p>
   <p class="block">确认后下载并解密这份备份。${item.compact?'拾题会重建省略的文件并逐一校验。':''}恢复会创建独立的资料库，保留当前资料，完成后可自行选择是否切换。</p>
   <p class="helper">切换后，新目录的自动备份默认暂停，可在设置中重新开启。</p>
   <p class="backup-error" id="backupConfirmNotice" role="status"></p>`,
   btn('backupBack','取消')+btn('backupRestore:'+item.id,'确认恢复','','primary'),'small backup-confirm')
  $('.backup-confirm [data-do="backupBack"]').focus()
 }
 function confirmUpload(auto){
  const action=auto?'backupEnable':'backupUpload'
  const detail=auto?'当前未上传的改动和以后的修改会在最后一次更改 5 分钟后自动上传。退出时也会尝试上传，失败后会自动重试。':'本次会将当前资料库加密后上传到云端。'+(status.enabled?'':'本次上传不会开启自动备份。')
  modal(auto?'开启自动云端备份？':'上传当前资料库？',
   `${destination()?'<p>上传到　'+esc(destination())+'</p>':''}<p>${detail}</p><p class="block">新备份通过校验后会替换此资料库在云端的上一份备份。</p>
    <p class="helper">只精简上传副本，本机资料不变。恢复精简备份需要拾题 1.15.6 或更新版本。</p>`,
   btn('close','取消')+btn(action,auto?'确认开启':'确认上传','','primary'),'small backup-consent')
  $('.backup-consent').destination=destination()
  $('.backup-consent').destinationId=account()?.destinationId
  $('.backup-consent .modfoot [data-do="close"]').focus()
 }
 async function action(name,id){
  if(busy||pending)return
  if(name==='backupBack')return history()
  if(readError)return poll()
  if(name==='backupAccount')return accountAction(id)
  if(!canRun())return
  let params={}
  switch(name){
   case 'backupToggle':
    if(!status.enabled)return confirmUpload(true)
    params.enabled=false
    break
   case 'backupNow':return confirmUpload(false)
   case 'backupEnable':case 'backupUpload':
    if(!$('.backup-consent .primary[data-do="'+name+'"]'))return
    if($('.backup-consent').destination!==destination()||$('.backup-consent').destinationId!==account()?.destinationId){closeDialog();return toast('备份账号已变化，请重新确认。')}
    closeDialog()
    params.confirmed=true
    if(name==='backupEnable'){
     name='backupToggle'
     params.enabled=true
    }else name='backupNow'
    break
   case 'backupHistory':case 'backupRefresh':name='backupHistory';if(!$('#backupList'))history();break
   case 'backupPick':{
    const item=versions().find(s=>s.id===id)
    if(item)return confirmRestore(item)
    return history()
   }
   case 'backupRestore':
    if(!$('.backup-confirm')||!versions().some(s=>s.id===id))return history()
    params.id=id
    history()
    break
   case 'backupSwitch':break
   default:return
  }
  if(name==='backupToggle'||name==='backupNow')params.destinationId=account()?.destinationId
  sequence++
  clearTimeout(timer)
  pending=name
  actionError=''
  paint()
  try{
   if(['backupNow','backupRestore','backupSwitch'].includes(name))await flush()
   if(name==='backupSwitch'){
    const key=status.restored?.key
    if(/^[a-f0-9]{32}$/.test(key)&&!desktopSend('backupSwitch',{key}))throw Error('请在拾题桌面版切换资料库。')
   }else status=await request(name,params)
  }catch(e){actionError=e.message}
  finally{pending='';paint();schedule()}
 }
 return {panel,action}
})()
