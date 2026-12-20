// SHITI_QA, empty disposable library. Deliberately lose a real HTTP receipt.
const check=(ok,msg)=>{if(!ok)throw Error(msg)}
const original=request
try{
 check(rev===0&&!catalog.length,'requires empty QA library')
 let attempts=[]
 request=async(op,p,...rest)=>{
  if(op!=='save')return original(op,p,...rest)
  attempts.push(JSON.stringify(p))
  const response=await original(op,p)
  if(attempts.length===1){
   data.name='继续编辑'
   save()
   throw Object.assign(Error('测试回执丢失'),{disconnected:true})
  }
  return response
 }
 data.name='初次保存'
 save();await flush()
 check(attempts.length===3&&attempts[0]===attempts[1]&&attempts[2]!==attempts[1],'changed retry')
 check(rev===2&&(await original('library')).data.name==='继续编辑','lost newer edit')
 request=(op,...rest)=>op==='save'?Promise.reject(Object.assign(Error('磁盘写入失败'),{status:400})):original(op,...rest)
 data.name='等待重试'
 save()
 check(!await desktopHide()&&dirty&&$('.task-error')&&!$('#app').inert,'failed close')
 request=original
 await handleLive('retrySave')
 check(rev===3&&!dirty&&!saving&&!pendingSave,'save retry')
 await original('save',{rev,data:{...data,name:'其他窗口'},operationId:newStudyId()})
 data.name='本地编辑';save()
 check(!await desktopHide()&&dirty&&$('[data-do="keepEdits"]'),'expected conflict')
 await keepEdits()
 check(!dirty&&data.name==='其他窗口'&&rev===4,'reload')
 closeDialog()
 await showHistory()
 check($$('.backup-version').length===4,'history list')
 closeDialog()
 return 'OK'
}catch(e){return String(e.message)}finally{request=original}
