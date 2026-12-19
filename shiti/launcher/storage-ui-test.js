// Disposable SHITI_QA target. Never opens Finder or an external data folder.
const check=(ok,msg)=>{if(!ok)throw Error(msg)}
const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms))
try{
 desktopCommand('settings')
 $('[data-do="storageSettings"]').click()
 for(let i=0;i<50&&!storagePath;i++)await wait(50)
 const display=$('[data-storage-path]')
 check(storagePath.endsWith('/本机资料')&&display.textContent===storagePath,'active QA folder')
 check(['storageReveal','storageCopy','storageSwitch'].every(id=>$('.dialog [data-do="'+id+'"]')),'actions')
 const original=storagePath
 shitiStorageReady('/test/<i>路径</i> & 路径'.repeat(8))
 check(!display.querySelector('i')&&display.scrollWidth<=display.clientWidth+2,'path escaping and wrapping')
 shitiStorageReady(original)
 busy=true
 check(await closeForStorageChange()==='busy','active-job protection')
 busy=false
 desktopSend('snapshot',{name:'storage'})
 await wait(500)
 $('.modfoot [data-do="close"]').click()
 desktopCommand('about')
 check($('[data-storage-path]').textContent===original,'about location')
 return 'OK'
}catch(e){return ('Storage '+e.message).slice(0,90)}
