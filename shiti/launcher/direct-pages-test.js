// SHITI_QA only. Use the isolated copy with one four-page and one single-page exam.
const check=(ok,why)=>{if(!ok)throw Error(why)}
const wait=ms=>new Promise(done=>setTimeout(done,ms))
const until=async(test,why)=>{
 for(let i=0;i<180;i++){if(test())return;await wait(50)}
 throw Error(why)
}
const shot=async name=>{await wait(320);desktopSend('snapshot',{name});await wait(300)}
const sender=request,revision=rev,original=JSON.stringify(data.pages)
const groups=examGroups(),multi=groups.find(g=>g.length===4),single=groups.find(g=>g.length===1)
const card=g=>$('#papersList .exam-card[data-exam="'+g[0].id+'"]')
const target=p=>'[data-do="openPage:'+p.id+'"]'
const frame=()=>$('#editor')?.contentDocument
const accessible=el=>!!el?.getClientRects().length
let intermediate=false,unexpected=false
const watch=new MutationObserver(records=>{
 for(const r of records)for(const el of r.addedNodes){
  const old='.exam-work,.exam-stream,.full-sheet'
  if(el.matches?.(old)||el.querySelector?.(old))intermediate=true
 }
})
const show=(g,open)=>{
 const toggle=card(g).querySelector('.exam-toggle'),film=card(g).querySelector('.exam-film')
 if(toggle.getAttribute('aria-expanded')!==String(open))toggle.click()
 check(route==='papers'&&!$('#editor,.dialog')&&toggle.getAttribute('aria-expanded')===String(open)&&
  accessible(film)===open,'title should only fold or expand')
 if(open)check(g.every(p=>accessible(film.querySelector(target(p)))),'missing thumbnails')
}
const visit=async(p,fromTab=false)=>{
 const before=frame(),group=examPages(p)
 const trigger=$((fromTab?'.exam-editor-bar .page-number':'.exam-film ')+target(p))
 check(accessible(trigger)&&!trigger.disabled,'missing page link '+p.part)
 // Use the actual image child to cover event delegation on the thumbnail.
 ;(trigger.querySelector('img')||trigger).click()
 await until(()=>route==='spark'&&current?.id===p.id&&frame()!==before&&
   frame()?.body?.classList.contains('paired-review'),'editor not loaded '+p.part)
 const doc=frame()
 check(!intermediate&&!$('.dialog,.exam-work,.exam-stream'),'intermediate preview')
 check(doc.querySelector('#pageTitle')?.textContent===pageName(p),'wrong editor title '+p.part)
 check(accessible(doc.querySelector('#comparePane'))&&
  doc.querySelector('#compareArt use')?.getAttribute('href')==='#teacherSheet','missing original')
 const list=Array.from(doc.querySelectorAll('#cards .card')),boxes=draft(p)
 check(list.length===boxes.length&&Number(doc.querySelector('#count').textContent)===boxes.length&&
  list.every((node,i)=>Number(node.dataset.key)===boxes[i].key&&!!node.querySelector('.toggle.done')===boxes[i].ok),
  'wrong selection list '+p.part)
 check(doc.querySelectorAll('#compareLayer .box').length===boxes.length,'wrong mirrored selection count')
 if(group.length>1){
  const tabs=group.map(q=>$('.exam-editor-bar .page-number'+target(q)))
  check(tabs.every(accessible),'incomplete page tabs')
  const active=tabs.filter(el=>el.matches('[aria-current="page"]'))
  check(active.length===1&&active[0].dataset.do==='openPage:'+p.id,'wrong active tab '+p.part)
  active[0].click()
  await wait(60)
  check(frame()===doc,'active page click reloaded editor')
 }
}
const back=async()=>{
 const button=$('.exam-editor-bar [data-do="go:papers"]')
 check(accessible(button),'missing return to papers')
 button.click()
 await until(()=>route==='papers'&&card(multi)&&!$('#editor,.dialog'),'back to exam list')
}
try{
 check(groups.length===2&&multi&&single&&catalog.every(p=>p.questions&&p.teacher)&&
  checked().length===11&&!dirty,'wrong QA fixture')
 request=(op,...args)=>{
  if(!['library','layers','previewSources'].includes(op)&&!catalog.some(p=>op==='editor/'+p.id||op==='typeset/'+p.id)){
   unexpected=true
   throw Error('unexpected write or network job')
  }
  return sender(op,...args)
 }
 watch.observe($('#view'),{subtree:true,childList:true})
 watch.observe($('#layer'),{subtree:true,childList:true})
 go('papers')
 show(multi,true)
 show(multi,false)
 show(multi,true)
 for(const n of [4,2,3,1]){
  await visit(multi[n-1])
  if(n===4)await shot('direct-page-4')
  if(n===1)for(const part of [2,4,3,1])await visit(multi[part-1],true)
  await back()
  check(accessible(card(multi).querySelector('.exam-film')),'lost expanded exam on return')
 }
 show(single,true)
 await visit(single[0])
 await shot('direct-single')
 await back()
 check(!intermediate&&!unexpected&&!dirty&&!saving&&rev===revision&&JSON.stringify(data.pages)===original,
  'unexpected preview, request or archive change')
 return 'OK'
}catch(e){return 'Direct pages '+String(e.message).slice(0,95)+' '+String(e.line||'')}
finally{request=sender;watch.disconnect()}
