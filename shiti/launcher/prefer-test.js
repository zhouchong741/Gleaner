// SHITI_QA_OUTPUT=prefer zsh shiti/launcher/source-check.zsh. Synthetic fixture only.
const check=(ok,why)=>{if(!ok)throw Error(why)}
const hit=selector=>{const el=$(selector);check(el&&!el.disabled,selector);el.click()}
const wait=async fn=>{
 for(let i=0;i<200;i++){if(fn())return;await new Promise(resolve=>setTimeout(resolve,50))}
 throw Error('timeout')
}
const layers=root=>$$(root+' .sheet-figure use').map(node=>{
 const ref=node.getAttribute('href')
 return ref.startsWith('#teacherSheet')?'O':ref.startsWith('#aiPrintQuestion')?'A':'?'
}).join('')
const preview='.mixed-preview .print-preview'
const pick=(index,mode)=>{
 const button=$('.mixed-preview [data-mix-index="'+index+'"] [data-mode="'+mode+'"]')
 check(button&&!button.disabled,'source unavailable '+index+' '+mode)
 button.click()
}
const originalRequest=request
try{
 const start=examGroups()[0]
 check(catalog.length===4&&start.length===4&&start.every(p=>
  p.title==='二年级数学单元练习（合成样例）'&&!p.teacher&&draft(p)?.length===2
 ),'need fresh teacher fixture')
 let cloud=false
 request=async (op,...args)=>{
  if(['recognize','recognizeGroup','matchPDF'].includes(op)){cloud=true;throw Error('unexpected AI request')}
  return originalRequest(op,...args)
 }
 for(const p of start)Object.assign(state(p),{boxes:draft(p).map(b=>({...b,ok:true})),draft:null})
 invalidateSelections()
 save()
 await flush()
 await practicePreview(start[0])
 check(layers(preview)==='AAAAAAAA','AI before attachment')
 closeDialog()

 // Keep page four without an original. Simulate weak alignment and an
 // unmatched question on separate pages, without modifying the fixture files.
 const pdf=Uint8Array.from(atob('__A4__'),c=>c.charCodeAt(0))
 const mappings=start.slice(0,3).map(p=>({id:p.id,sha:p.body,number:p.part,half:'full'}))
 await perform('linkPDF',{id:start[0].id,mappings},pdf)
 await wait(()=>$('#editor')?.contentDocument?.querySelector('#cards .card'))
 await flush()
 const before=await request('library')
 const [weak,unmatched,normal,missing]=examPages(current)
 Object.assign(weak.teacher,{kind:'images',reliable:false})
 cachePrintMatches({pages:[{id:unmatched.id,version:unmatched.teacher.version,
  items:draft(unmatched).map(b=>({pid:unmatched.id,key:b.key,matched:false}))}]})
 check([weak,unmatched,normal].every(selectedTeacher)&&!selectedTeacher(missing),'editor source')
 openEditor(weak.id)
 await wait(()=>$('#editor')?.contentDocument?.querySelector('.reference button'))
 $('#editor').contentDocument.querySelector('.reference button').click()
 check($('.source-dialog.attached'),'weak alignment management')
 closeDialog()
 $('.proof-actions .output-scope').click()
 await wait(()=>$('.mixed-preview .more-trigger'))
 $('.mixed-preview .more-trigger').click()
 $('.mixed-preview [data-do^="singlePreview:"]').click()
 await wait(()=>$('.mixed-preview .mix-only'))
 check(layers(preview)==='OO','weak alignment page')
 closeDialog()
 await practicePreview(weak)
 check(layers(preview)==='OOOOOOAA','mixed exam defaults')
 const rows=examPlan(weak).rows
 check(!mixNote(rows[4])&&!mixNote(rows[6]),'routine original or missing attachment repeated as warning')
 for(const i of [0,2]){
  const row=rows[i]
  check(row.mode==='original'&&sameRegion(row.b,row.original)&&mixNote(row),'missing crop or warning '+i)
 }
 check($('.mixed-preview [data-mix-index="6"] [data-mode="original"]').disabled,'missing source selectable')
 pick(0,'ai')
 check(layers(preview)==='AOOOOOAA','manual AI')
 check(examPlan(weak).rows[0].mode==='original','temporary preview changed exam defaults')
 closeDialog()
 await practicePreview(weak)
 check(layers(preview)==='OOOOOOAA','restore original')
 closeDialog()

 desktopCommand('quiz')
 await wait(()=>$('#preview')&&!$('.loading-sources'))
 check(layers('#preview')==='OOOOOOAA','quiz defaults')
 await flush()
 const after=await request('library')
 check(after.rev===before.rev&&JSON.stringify(after.data.pages)===JSON.stringify(before.data.pages),'source selection changed archive')
 hit('.quiz-pick [data-mix-index="0"] [data-mode="ai"]')
 check(quizRows[0].mode==='ai'&&examPlan(weak).rows[0].mode==='original','quiz leaked into exam')
 check(mixRows(bookSelection())[0].mode==='original','quiz leaked into book')
 const native=shitiPreparePrint,sent=[]
 try{
  shitiPreparePrint=(items,options,pdf)=>sent.push({items,pdf})
  await printBook(true)
  check($('.print-check')&&!sent.length,'book missed original warning')
  hit('.print-check [data-review-index="0"]')
  hit('.quiz-review [data-do="useOther"]')
  if($('.quiz-review'))hit('.quiz-review [data-do="reviewBack"]')
  hit('.print-check [data-do="continueOutput"]')
  check(sent.length===1&&sent[0].pdf&&sent[0].items[0].printLayer.startsWith('aiPrintQuestion'),'book switch')
  await printExam(weak,false)
  check($('.print-check')&&sent.length===1,'exam missed original warning')
  hit('.print-check [data-do="continueOutput"]')
  check(sent.length===2&&!sent[1].pdf&&sent[1].items[0].printLayer.startsWith('teacherSheet'),'exam inherited book')
  check(quizRows[0].mode==='ai'&&selectedTeacher(weak),'direct output overwrote quiz or default')
 }finally{shitiPreparePrint=native}
 const chosen=quiz.keys.join()
 hit('.quiz .more-trigger')
 hit('[data-do="resetQuizSources"]')
 check(quizRows[0].mode==='original'&&quiz.keys.join()===chosen,'reset quiz sources')
 printMatches.clear()
 loadLibrary(after)
 check(examPlan(current).rows.map(r=>r.mode==='original'?'O':'A').join('')==='OOOOOOAA','reloaded defaults')
 check(!dirty&&!cloud&&rev===before.rev,'unexpected write or cloud request')
 return 'OK'
}catch(e){return 'Preference check '+String(e.message).slice(0,130)+' '+String(e.line||'')}
finally{request=originalRequest}
