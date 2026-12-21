// The host validates the top-level document and owns the privileged actions.
const windowsDesktop=!!window.chrome?.webview
const desktopBridge=windowsDesktop?window.chrome.webview:window.webkit?.messageHandlers?.shiti
const shortcutKey=windowsDesktop?'Ctrl+':'⌘'
const ocrName=windowsDesktop?'PP-OCR':'Apple Vision'
const vaultName=windowsDesktop?'凭据存储':'钥匙串'
function desktopSend(action, fields={}){
 if(!desktopBridge)return false
 desktopBridge.postMessage({action,...fields})
 return true
}
// The secure field and the key itself stay in the native app.
const nativeKeychain=!!desktopBridge
window.shitiKeyStatus=(status,message)=>{
 const badge=$('#keyState')
 if(badge){
  const saved=status==='saved',error=!saved&&status!=='empty'
  badge.textContent=error?'无法读取':saved?'已保存':'未设置'
  badge.className='tag '+(error?'orange':saved?'green':'')
  const edit=$('#keyEdit')
  edit.textContent=error?'重新检查':saved?'更换 API Key':'填写 API Key'
  edit.dataset.do=error?'keyStatus':'keyEdit'
  edit.disabled=false
  const remove=$('#keyDelete')
  if(remove)remove.hidden=!saved
 }
 if(message)toast(message)
}
function desktopCommand(command){
 if(recoveryMode)return
 if(busy||shitiPrintJob){toast('请先等待当前任务完成');return}
 if(command==='print'||command==='pdf')return shitiPrint(command==='pdf')
 if(command==='find'){
  if(inExam())go('papers')
  if(!['book','papers'].includes(route))chooseFilter('全部')
  const input=$('#bookSearch')||$('#paperSearch')
  if(input){input.focus();input.select()}
  return
 }
 if(command==='help')return help()
 if(command==='addPDF')return addCurrentPDF()
 if(command==='about')return about()
 if(command==='open'){
  if(!$('#uploadImage'))go('scan')
  $('#uploadImage').click()
  return
 }
 if(Object.hasOwn(titles,command))action('go:'+command)
}
async function desktopHide(){
 const app=$('#app'),layer=$('#layer'),before=[app.inert,layer.inert]
 app.inert=layer.inert=true
 try{await flush();return true}
 catch(e){showError(e);return false}
 finally{[app.inert,layer.inert]=before}
}
async function desktopClose(owned){
 if(busy||shitiPrintJob)return {state:'busy'}
 const app=$('#app'),layer=$('#layer'),before=[app.inert,layer.inert]
 app.inert=layer.inert=true
 try{
  try{await flush()}catch(e){showError(e);return {state:'unsaved'}}
  if(owned){
   try{await request('quit',{})}catch{return {state:'server'}}
  }
  return {state:'closed'}
 }finally{[app.inert,layer.inert]=before}
}

// The native host alone supplies paths and presents folder pickers. Never accept
// a path argument from a script message or persist paths in the student's archive.
let storagePath=''
window.shitiStorageReady=path=>{
 storagePath=path
 for(const el of $$('[data-storage-path]'))el.textContent=path
}
async function closeForStorageChange(){
 if(busy||shitiPrintJob||scannerTest)return 'busy'
 const app=$('#app'),layer=$('#layer')
 app.inert=layer.inert=true
 const {state}=await desktopClose(true)
 if(state!=='closed'){
  app.inert=layer.inert=false
  return state
 }
 busy=true
 document.body.innerHTML='<div class="empty"><h2>正在切换资料库…</h2><p>请保持磁盘连接，完成后会重新载入拾题。</p></div>'
 return state
}
