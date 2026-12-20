// SHITI_QA_OUTPUT=images zsh shiti/launcher/source-check.zsh
// Only run in the native QA bundle with the disposable teacher fixture.
const check=(ok,label)=>{if(!ok)throw Error(label)}
const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms))
const until=async (predicate,label)=>{
 for(let i=0;i<600;i++){if(predicate())return;await pause(100)}
 throw Error(label)
}
const shot=async name=>{await pause(380);desktopSend('snapshot',{name});await pause(280)}
const hit=selector=>{
 const el=$(selector)
 check(el&&!el.disabled&&el.getClientRects().length,'unavailable '+selector)
 el.click()
}
const openChooser=()=>{
 hit('.paper-output .more-trigger')
 hit('.paper-output .source-button')
 const input=$('#uploadPDF')
 check(input?.multiple&&/pdf/i.test(input.accept)&&/jpe?g/i.test(input.accept)&&/png/i.test(input.accept),'file filter')
}
const upload=async (files,drop=false)=>{
 const dt=new DataTransfer()
 for(const file of files)dt.items.add(file)
 if(drop){
  const event=new Event('drop',{bubbles:true,cancelable:true})
  Object.defineProperty(event,'dataTransfer',{value:dt})
  $('#pdfDrop').dispatchEvent(event)
  check(event.defaultPrevented,'unhandled drop')
 }else{
  const input=$('#uploadPDF')
  input.files=dt.files
  input.dispatchEvent(new Event('change',{bubbles:true}))
 }
 await until(()=>$('#linkPDF')||$('#pdfError')?.textContent,'mapping timeout')
 return $('#pdfError')?.textContent||''
}
const file=(name,encoded,type)=>new File([Uint8Array.from(atob(encoded),c=>c.charCodeAt(0))],name,{type})
const requestLocal=request
try{
 const start=examGroups()[0]
 check(catalog.length===4&&start?.length===4&&start.every(p=>
   p.title==='二年级数学单元练习（合成样例）'&&!p.teacher&&draft(p)?.length===2),'need a fresh teacher fixture')
 request=async (op,...args)=>{
  if(['recognize','recognizeGroup','matchPDF'].includes(op))throw Error('unexpected AI request')
  return requestLocal(op,...args)
 }
 for(const p of start)Object.assign(state(p),{boxes:draft(p).map(b=>({...b,ok:true})),draft:null})
 invalidateSelections()
 save()
 await flush()
 const boxes=()=>JSON.stringify(examGroups()[0].map(p=>draft(p)))
 const initial=boxes()
 const pictures=__IMAGE_FIXTURES__.map(([name,encoded])=>file(name,encoded,name.endsWith('.jpg')?'image/jpeg':'image/png'))
 desktopCommand('papers')
 openChooser()
 await shot('image-chooser')
 const mixed=await upload([file('原版.pdf','__A4__','application/pdf'),pictures[0]],true)
 check(mixed&&!$('#linkPDF'),'mixed PDF and image accepted')
 hit('.modhead [data-do="close"]')
 openChooser()
 const single=await upload([pictures[0]])
 check(!single&&$('#linkPDF'),single||'single image')
 check($$('#sourcePairs .pdf-thumb img').length===1&&$('#pairPage0').value==='1','one image should link only the current page')
 hit('.modhead [data-do="close"]')
 check((await request('library')).library.every(p=>!p.teacher),'preview modified library')
 openChooser()
 const error=await upload(pictures.slice().reverse(),true)
 check(!error&&$('#linkPDF'),error||'multi-image mapping')
 check(start.every((p,i)=>$('#pairPage'+i)?.value===String(i+1)&&$('#pairHalf'+i)?.value==='full'),'image order')
 check(pictures.every((p,i)=>$('#pairPage'+i).selectedOptions[0].label.includes(p.name)),'filename order')
 const thumbs=$$('#sourcePairs .pdf-thumb img')
 check(thumbs.length===4&&new Set(thumbs.map(img=>img.src)).size===4,'missing or repeated thumbnail')
 await until(()=>thumbs.every(img=>img.naturalWidth>0),'thumbnail decode')
 await shot('image-mapping')
 hit('#linkPDF')
 await until(()=>!busy,'image registration timeout')
 check(!$('.dialog'),$('#pdfError')?.textContent||'registration error')
 const frame=()=>$('#editor')?.contentDocument
 await until(()=>frame()?.body?.classList.contains('comparing')&&frame().querySelector('#cards .card'),'original comparison')
 const pages=examPages(current)
 check(pages.every(p=>p.teacher?.kind==='images'&&p.teacher.reliable&&p.teacher.count===4&&p.teacher.number===p.part),'image registration metadata')
 check(frame().querySelector('#compareArt use')?.getAttribute('href')==='#teacherSheet','wrong comparison source')
 check(boxes()===initial&&pages.every(selectedTeacher)&&paperStart().teacher,'image original default or boxes changed')
 await shot('image-comparison')
 desktopCommand('addPDF')
 hit('.source-dialog [data-do="editMapping"]')
 check($('#pdfPage').getAttribute('aria-label')==='图片序号'&&$('#pdfPage').options.length===4,'image number picker')
 const linked=current.teacher.version
 hit('.pick-button[data-select="pdfPage"]')
 hit('#pdfPage-list-'+(current.teacher.number===1?1:0))
 await until(()=>!$('#saveAlignment').disabled&&$('#sourcePreview').src.startsWith('data:image/'),'image preview')
 hit('.source-dialog [data-do="cancelMapping"]')
 hit('.source-dialog .modhead [data-do="close"]')
 check(current.teacher.version===linked&&boxes()===initial,'preview changed image source')
 check(examPlan(current).rows.every(r=>r.mode==='original'),'image default in exam plan')
 await practicePreview(current)
 const layers=$$('.practice-preview .print-preview .sheet-figure use').map(use=>use.getAttribute('href'))
 check(layers.join()===pages.flatMap(p=>draft(p).map(()=>'#teacherSheet'+p.id)).join(),'exercise omitted original images')
 await shot('image-exercises')
 hit('.practice-preview .modfoot .output-pdf')
 await until(()=>!shitiPrintJob&&$('#toast').textContent.includes('PDF 已保存'),'PDF export')
 check(boxes()===initial,'export changed questions')
 return 'OK'
}catch(e){return 'Image check '+String(e.message).slice(0,150)+' '+String(e.line||'')}
finally{request=requestLocal}
