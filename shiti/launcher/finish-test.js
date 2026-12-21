// SHITI_QA_OUTPUT=finish zsh shiti/launcher/source-check.zsh
// Synthetic single-page papers in a disposable library. No cloud or printer.
const check=(ok,label)=>{if(!ok)throw Error(label)}
const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms))
const until=async (fn,label)=>{
 for(let n=0;n<250;n++){if(fn())return;await pause(60)}
 throw Error(label)
}
const originalRequest=request
let cloudCalls=0,lost=0
const writes=[]
try{
 const page=catalog.at(-1)
 check(examGroups().length===4&&catalog.every(p=>p.title.includes('合成样例'))&&!data.boxes.length,'wrong fixture')
 request=async (name,...args)=>{
  if(['recognize','recognizeGroup','matchPDF'].includes(name)){cloudCalls++;throw Error('unexpected cloud job')}
  const result=await originalRequest(name,...args)
  if(name==='save'&&lost){
   writes.push(args[0].operationId)
   if(--lost>0)throw Object.assign(Error('simulated lost receipt'),{disconnected:true})
  }
  return result
 }
 desktopCommand('papers')
 const paper=()=>$('.exam-card[data-exam="'+page.id+'"]')
 check(paper().querySelector('.source-button').textContent.trim()==='添加原卷','add original')
 check(!paper().querySelector('[data-do^="sourceAI:"]'),'match action without an original')
 check(paper().querySelector('[data-do^="correct:"]').textContent.trim()==='继续校对','pending review')
 const pdf=Uint8Array.from(atob('__A4__'),c=>c.charCodeAt(0))
 await perform('linkPDF',{id:page.id,mappings:[{id:page.id,sha:page.body,number:1,half:'full'}]},pdf)
 const frame=()=>$('#editor')?.contentDocument
 await until(()=>frame()?.body?.classList.contains('paired-review'),'paired sheet')
 const navItem=$('.navbtn[data-do="go:spark"]')
 check(navItem.querySelector('span').textContent==='校对错题'&&navItem.title==='校对错题'&&$('#top h1').textContent==='校对错题','review navigation and title')
 const doc=frame(),button=doc.querySelector('#finish')
 const saved=async ()=>(await request('library')).data.pages[page.id]
 const idle=()=>!busy&&!dirty&&!saving
 check(button.textContent.trim()==='完成校对'&&draft(current).every(b=>!b.ok),'initial label')
 await flush()
 const initial=rev
 lost=3
 button.click()
 button.click()
 await until(()=>!busy&&dirty&&$('.task-error [data-do="retrySave"]'),'lost receipts')
 check(data.boxes.length===2&&(await saved()).boxes.length===2,'old boxes restored after lost receipts')
 $('.task-error [data-do="retrySave"]').click()
 await until(()=>idle()&&data.boxes.length===2,'finish')
 check(rev===initial+1&&writes.length===3&&new Set(writes).size===1,'stale write on retry')
 const entry=await saved()
 check(entry.boxes.length===2&&entry.boxes.every(b=>b.ok)&&entry.draft===null,'saved questions')
 check(frame()===doc&&!$('.dialog')&&!doc.querySelector('dialog[open]'),'unexpected preview or reload')
 check($('.proof-actions .output-scope').textContent.includes('2 题')&&$('.navbtn[data-do="go:book"] em').textContent==='2','counts')
 check($$('.proof-actions button').every(b=>!b.disabled),'outputs disabled')
 const version=rev
 button.click()
 await until(idle,'repeat save')
 check(rev===version&&data.boxes.length===2&&!$('.dialog'),'duplicate submission')
 await pause(350)
 desktopSend('snapshot',{name:'finished-single'})
 await pause(350)
 // A newly committed, still-mounted page must have the same safety check as a reopened one.
 let asked=0
 editorWindow().confirm=()=>{asked++;return false}
 for(let i=0;i<2;i++)doc.querySelector('.card .remove').click()
 check(button.textContent.trim()==='清空本页错题','missing clear warning')
 button.click()
 await until(idle,'pending draft')
 check(asked===1&&(await saved()).boxes.length===2,'cancelled clear lost questions')
 doc.querySelector('#undo').click()
 await until(idle,'undo')
 check(button.textContent.trim()==='完成校对','label after undo')
 button.click()
 await until(()=>idle()&&data.boxes.length===1,'update in place')
 check((await saved()).boxes.length===1&&frame()===doc&&!$('.dialog'),'resubmit')
 $('.proof-actions .output-scope').click()
 await until(()=>$('.mixed-preview .output-info')?.textContent.includes('1 题'),'manual preview')
 closeDialog()
 desktopCommand('papers')
 let card=paper()
 if(card.querySelector('.exam-film').hidden)card.querySelector('.exam-toggle').click()
 let menu=card.querySelector('.more-list')
 const actions=Array.from(menu.querySelectorAll('button'),b=>b.dataset.do.split(':')[0])
 check(actions.join(',')==='runInfo,pdf,sourceAI,again,viewScans,paperPDF,rename,removePaper','menu '+actions)
 const label=action=>menu.querySelector('[data-do^="'+action+':"]').textContent.trim()
 check(label('pdf').startsWith('管理原卷')&&label('pdf').includes('已对齐'),'original management')
 check(label('rename')==='重命名'&&label('runInfo')==='识别记录','paper commands')
 check(label('sourceAI')==='AI 匹配原题','unmatched original')
 check(!card.querySelector('.exam-info').textContent.match(/AI 整理|原卷原题/),'duplicate source badge')
 check(card.querySelectorAll('[data-do^="previewExam:"]').length===1,'preview count')
 check(card.querySelector('.output-pdf')&&card.querySelector('.output-print'),'card outputs')
 card.querySelector('.film-item').click()
 await until(()=>current.id===page.id&&frame()?.body?.classList.contains('paired-review'),'direct thumbnail')
 check(!$('.exam-work,.dialog,.page-picker'),'unexpected intermediate or single-page picker')
 $('.exam-editor-bar [data-do="go:papers"]').click()
 paper().querySelector('[data-do^="viewScans:"]').click()
 check($('.exam-preview .chosen').textContent==='扫描原卷','scan viewer')
 $('[data-do="examView:空白卷"]').click()
 check($('.exam-stream>.sheet-img')&&$('.exam-preview .chosen').textContent==='空白卷','blank switch')
 desktopCommand('papers')
 card=paper()
 menu=card.querySelector('.more-list')
 check(!menu.querySelector('[data-do^="correct:"]'),'duplicate review action')
 card.querySelector('.film-item').click()
 await until(()=>current.id===page.id&&frame()?.body?.classList.contains('paired-review'),'reopen review')
 check(!$('.dialog')&&data.boxes.length===1&&idle(),'review changed confirmed questions')
 // Exercise the card with a failed automatic job, then simulate a saved offline match.
 const p=current,b=draft(p)[0],stamp={body:p.body,version:p.teacher.version}
 const matchAction=()=>{
  desktopCommand('papers')
  paper().querySelector('.more-trigger').click()
  return paper().querySelector('[data-do^="sourceAI:"]')
 }
 p.autoMatch={...stamp,failed:true}
 check(matchAction().textContent.trim()==='重新匹配原题','failed match')
 const {key,id,x,y,w,h}=b
 p.autoMatch={...stamp,id:p.id,part:p.part,model:'offline',usage:{},elapsed:0,
  items:[{pid:p.id,part:p.part,key,from:{key,id,x,y,w,h},matched:true,title:'样例题',instruction:'',x,y,w,h}]}
 const cached=matchAction(),beforeView=rev
 check(cached.textContent.trim()==='查看匹配结果','saved match label')
 await pause(260)
 desktopSend('snapshot',{name:'match-menu'})
 await pause(230)
 cached.click()
 await until(()=>$('.source-report')||$('#runMatch'),'open cached result')
 check($('.source-report')&&!$('#runMatch')&&rev===beforeView&&idle()&&!cloudCalls,'saved result unexpectedly asked for a new job')
 closeDialog()
 b.x+=1
 check(matchAction().textContent.trim()==='AI 匹配原题','stale match after manual edit')
 b.x-=1
 // A manual match from an earlier session is available only on disk.
 const disk=p.autoMatch,guarded=request
 delete p.autoMatch
 printMatches.clear()
 request=async (op,...args)=>op==='previewSources'?{pages:[disk]}:guarded(op,...args)
 const diskAction=matchAction()
 await until(()=>diskAction.textContent.trim()==='查看匹配结果','disk cache status')
 diskAction.click()
 await until(()=>$('.source-report'),'disk cache preview')
 check(!cloudCalls&&rev===beforeView&&idle(),'disk cache triggered a job or write')
 closeDialog()
 printMatches.clear()
 request=async (op,...args)=>op==='previewSources'?{pages:[],failed:[p.id],retries:{[p.id]:'b'.repeat(32)}}:guarded(op,...args)
 const retry=matchAction()
 await until(()=>retry.textContent.trim()==='重新匹配原题','disk failure status')
 retry.click()
 await until(()=>$('#runMatch')?.disabled,'retry missing consent')
 $('#approveMatch').click()
 check($('#runMatch').disabled&&!$('#retryMatchConsent').checked,'unconfirmed match retry')
 $('#retryMatchConsent').click()
 check(!$('#runMatch').disabled,'confirmed match retry')
 check(!cloudCalls&&rev===beforeView,'unconfirmed retry submitted')
 return 'OK'
}catch(e){return 'Single-page check '+String(e.message).slice(0,125)+' '+String(e.line||'')}
finally{request=originalRequest}
