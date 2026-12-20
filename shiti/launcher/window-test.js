// Test driver loaded via callAsyncJavaScript by the isolated SHITI_QA target.
const pause=ms=>new Promise(r=>setTimeout(r,ms))
const assert=(v,tag)=>{if(!v)throw Error(tag)}
const until=async (fn,tag,seconds=10)=>{
 for(let i=0;i<seconds*10;i++){
   if(fn())return
   await pause(100)
 }
 throw Error(tag)
}
const shot=async name=>{await pause(360);desktopSend('snapshot',{name});await pause(270)}
const hit=(sel,doc=document)=>{const n=doc.querySelector(sel);assert(n,'missing '+sel);n.click()}
try{
 await pause(300)
 assert(!!document.querySelector('.hero'),'home')
 await shot('home')
 desktopCommand('scan')
 assert(!!document.querySelector('#uploadImage'),'import')
 hit('[data-do="size:A3 对折"]')
 hit('[data-do="subject:英语"]')
 await shot('scan')
 desktopCommand('papers')
 if(!catalog.length){
   desktopCommand('settings')
   await shot('settings')
   return 'OK'
 }
 assert(!!current?.questions,'recognized paper')
 desktopCommand('spark')
 const frame=()=>document.querySelector('#editor')?.contentDocument
 await until(()=>frame()?.querySelector('#cards .card'),'editor load')
 const doc=frame()
 await shot('editor')
 let n=doc.querySelectorAll('.card').length
 hit('.card .remove',doc)
 assert(doc.querySelectorAll('.card').length===n-1,'remove')
 hit('#undo',doc)
 assert(doc.querySelectorAll('.card').length===n,'undo')
 hit('#blank',doc)
 hit('.card',doc)
 hit('#correctText',doc)
 await until(()=>document.querySelector('.fix-fields input'),'text correction')
 await shot('edit')
 hit('[data-do="close"]')
 hit('#marked',doc)
 await flush()
 desktopCommand('book')
 assert(document.querySelectorAll('.entry').length>0,'archived')
 hit('.entry .star')
 await flush()
 hit('.entry .star')
 await flush()
 await shot('book')
 desktopCommand('date')
 hit('[data-do="practice"]')
 hit('[data-do="reveal"]')
 await shot('review')
 hit('[data-do="close"]')
 desktopCommand('quiz')
 await until(()=>document.querySelector('#preview .sheet-page')&&!document.querySelector('.loading-sources'),'print preview')
 hit('[data-do="quizSettings"]')
 hit('#answers')
 hit('[data-do="applyQuizSettings"]')
 assert(quiz.answers,'answers setting')
 assert(document.querySelectorAll('#preview .sheet-page').length>=2,'answers')
 await shot('quiz')
 hit('#pdfExport')
 await until(()=>!shitiPrintJob,'export',18)
 assert(!document.querySelector('.dialog'),'unexpected dialog')
 if(typeof nativePanelTest!=='undefined')await nativePanelTest()
 desktopCommand('chart')
 await shot('chart')
 desktopCommand('settings')
 await shot('settings')
 return 'OK'
}catch(error){
 return ('UI check - '+String(error?.message||'unknown')).slice(0,160).replace(/[A-Za-z0-9_-]{38,}/g,'[private]')
}
