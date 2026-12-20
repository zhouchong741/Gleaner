// SHITI_QA only. Use a disposable, complete five-page copy, including teacher.pdf.
// The final step deliberately changes one page of the four-page copy.
const check=(ok,why)=>{if(!ok)throw Error(why)}
const wait=ms=>new Promise(done=>setTimeout(done,ms))
const until=async(test,why)=>{
 for(let i=0;i<600;i++){if(test())return;await wait(50)}
 throw Error(why)
}
const shot=async name=>{await wait(320);desktopSend('snapshot',{name});await wait(300)}
const visible=el=>!!el?.getClientRects().length
const loaded=img=>img?.complete&&img.naturalWidth>0
const picture=img=>{
 const c=document.createElement('canvas')
 c.width=c.height=96
 c.getContext('2d').drawImage(img,0,0,96,96)
 return c.toDataURL()
}
const sender=request,revision=rev,original=JSON.stringify(data.pages)
const pages=examGroups().find(g=>g.length===4)
const versions=new Map(catalog.map(p=>[p.id,p.teacher]))
const unchanged=p=>p.teacher?.version===versions.get(p.id)?.version&&
 p.teacher?.alignedSha===versions.get(p.id)?.alignedSha
const dialog=()=>$('.source-dialog.attached')
const pair=()=>$$('.source-dialog .align-compare img')
const active=()=>$('.source-dialog .page-number[aria-current="page"]')?.dataset.do
const disabled=()=>$('#saveAlignment')?.disabled
const click=action=>{
 const el=$('.dialog [data-do="'+action+'"]')
 check(visible(el)&&!el.disabled,'missing action '+action)
 el.click()
}
const visit=async p=>{
 const key='sourcePage:'+p.id
 if(active()!==key)clickPage(p)
 await until(()=>dialog()&&active()===key&&pdfSession?.p?.id===p.id&&
   pair().length===2&&pair().every(loaded),'load scan '+p.part)
 check($$('.source-dialog .page-number[aria-current="page"]').length===1&&
   pair().every(img=>img.src.includes('/'+p.id+'/')),'wrong pair '+p.part)
 check(!$('.source-dialog [data-do^="comparePage:"],.source-dialog [data-do="useBlank"],.source-dialog [data-do="usePDF"]'),
   'duplicate actions')
 check(!visible($('.pdf-controls'))&&(!$('#saveAlignment')||disabled()),'expected collapsed controls and no active save')
}
function clickPage(p){
 const tab=$('.source-dialog .page-number[data-do="sourcePage:'+p.id+'"]')
 check(visible(tab)&&!tab.disabled,'missing tab '+p.part)
 tab.click()
}
const choose=(id,value)=>{
 const field=$('#'+id)
 check(field?.tagName==='SELECT'&&!field.disabled,'unavailable '+id)
 const trigger=$('.pick-button[data-select="'+id+'"]')
 check(visible(trigger)&&!trigger.disabled,'unavailable picker '+id)
 trigger.click()
 const index=Array.from(field.options).findIndex(o=>o.value===String(value))
 const row=$('#'+id+'-list-'+index)
 check(visible(row),'unknown option '+id)
 row.click()
 check(field.value===String(value)&&!$('.pick-menu'),'unapplied option '+id)
}
let writes=0,blocked=false,allowSave=false
try{
 check(catalog.length===5&&pages&&checked().length===11&&catalog.every(p=>p.questions&&p.teacher?.version)&&
   !dirty&&!saving,'wrong QA fixture')
 const target=pages[3],t=target.teacher,other=t.number===1?2:1,half=t.half||'full'
 check(t.count>=2,'need a multipage original')
 request=async(op,params,file)=>{
  if(op==='pdf'&&allowSave&&!writes&&params.id===target.id&&params.number===other&&!file)writes++
  else if(!['library','layers','previewSources','previewOriginal'].includes(op)&&!op.startsWith('job/')){
   blocked=true
   throw Error('unexpected request')
  }
  const result=await sender(op,params,file)
  if(op==='previewOriginal')await wait(180)
  return result
 }
 go('papers')
 const card=$('#papersList .exam-card[data-exam="'+pages[0].id+'"]')
 card.querySelector('.more-trigger').click()
 const manage=card.querySelector('.more-list [data-do^="pdf:"]')
 check(visible(manage)&&!card.querySelector('[data-do^="correct:"]'),'wrong menu')
 manage.click()
 await until(dialog,'missing management dialog')
 for(const n of [4,2,3,1])await visit(pages[n-1])
 await shot('source-default')
 await visit(target)
 const [scan,aligned]=pair().map(img=>img.src),before=picture(pair()[1])
 const preview=async previous=>{
  await until(()=>loaded(pair()[1])&&pair()[1].src.startsWith('data:image/')&&
    pair()[1].src!==previous&&disabled()===false,'preview not ready')
  check(pair()[0].src===scan&&active()==='sourcePage:'+target.id,'scan changed during preview')
  return pair()[1].src
 }
 click('editMapping')
 check(visible($('.pdf-controls'))&&disabled()&&['pdfPage','pdfRotation','pdfPart'].every(id=>$('#'+id)?.tagName==='SELECT'),
   'invalid edit controls')
 // Leave while a first, uncached preview is in flight.
 choose('pdfPage',other)
 check(disabled(),'save enabled before preview')
 clickPage(pages[1])
 await visit(pages[1])
 await wait(550)
 await visit(pages[1])
 await visit(target)
 click('editMapping')
 choose('pdfPage',other)
 const alternate=await preview(aligned)
 choose('pdfRotation',((t.rotation||0)+90)%360)
 const rotated=await preview(alternate)
 choose('pdfPart',half==='full'?'left':'full')
 const cropped=await preview(rotated)
 await shot('source-adjust')
 click('pdfCrop')
 await until(()=>loaded($('.crop-surface img')),'manual crop did not open')
 check($('.crop-surface img').src===cropped,'manual crop uses stale original')
 click('returnPDF')
 check(await preview(aligned)===cropped,'crop cancel lost preview')
 choose('pdfRotation',t.rotation||0)
 choose('pdfPart',half)
 choose('pdfPage',t.number)
 await until(()=>disabled()&&pair()[1]?.src===aligned&&!pair()[1].hasAttribute('aria-busy'),'reset should disable save')
 choose('pdfPage',other)
 check(await preview(aligned)===alternate,'wrong preview after switching pages')
 click('pdfCrop')
 await until(()=>loaded($('.crop-surface img')),'crop not ready')
 const board=$('.crop-surface'),r=board.getBoundingClientRect()
 // Synthetic pointer events have no native pointer to capture.
 board.setPointerCapture=()=>{}
 for(const [type,fraction] of [['pointerdown',.1],['pointermove',.8],['lostpointercapture',.8]]){
  $('#selection').dispatchEvent(new PointerEvent(type,{pointerId:3,bubbles:true,
   clientX:r.left+fraction*r.width,clientY:r.top+fraction*r.height}))
 }
 click('cropNow')
 await preview(alternate)
 check(pdfSession.rect&&Math.abs(pdfSession.rect[0]-.1)<.02&&Math.abs(pdfSession.rect[3]-.8)<.02,'wrong crop')
 check(!writes&&!blocked&&!dirty&&rev===revision&&(await request('library')).library.every(unchanged),
   'crop was committed before explicit save')
 click('cancelMapping')
 await visit(target)
 check(pair()[1].src===aligned&&!writes&&!blocked&&!dirty&&rev===revision&&JSON.stringify(data.pages)===original&&
   (await request('library')).library.every(unchanged),
   'cancel changed original')
 click('editMapping')
 choose('pdfPage',other)
 await preview(aligned)
 allowSave=true
 $('#saveAlignment').click()
 await until(()=>!busy&&writes===1&&dialog()&&findPage(target.id)?.teacher?.version!==t.version,
   'save did not reopen management')
 check(active()==='sourcePage:'+target.id,'save changed selected page')
 const saved=findPage(target.id)
 await visit(saved)
 check(saved.teacher.number===other&&pair()[0].src===scan&&pair()[1].src!==aligned&&picture(pair()[1])!==before,
   'saved preview did not update')
 check(!blocked&&writes===1&&catalog.length===5&&catalog.every(p=>p.id===target.id||unchanged(p)),
   'unexpected request or other page changed')
 return 'OK'
}catch(e){return 'Manage source '+String(e.message).slice(0,90)+' '+String(e.line||'')}
finally{request=sender}
