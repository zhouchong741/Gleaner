// Run only in the isolated native QA bundle on teacher-fixture.py data.
const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms))
const check=(ok,label)=>{if(!ok)throw Error(label)}
const until=async (fn,label)=>{for(let n=0;n<360;n++){if(fn())return;await wait(100)}throw Error(label)}
const hit=(sel,doc=document)=>{const b=doc.querySelector(sel);check(b&&!b.disabled,sel);b.click()}
const frame=()=>$('#editor')?.contentDocument
const loaded=()=>frame()?.querySelector('#cards .card')&&editorWindow().setComparison
const snap=async name=>{await wait(380);desktopSend('snapshot',{name});await wait(280)}
const visible=(sel,doc=frame())=>!!doc.querySelector(sel)?.getClientRects().length
const proofBar=()=>{
 check($$('.proof-actions button').length===3,'only preview, PDF and print belong in proof actions')
 for(const sel of ['.output-scope','.output-pdf','.output-print'])
  check(visible('.proof-actions '+sel,document),'missing proof action '+sel)
 check(!$('.exam-editor-bar .more-trigger,#toggleCompare,#practiceSource')&&!$('.exam-editor-bar').textContent.includes('单卷查看'),'obsolete proof options')
 const add='.exam-editor-bar .source-button'
 check(current.teacher?!$(add):visible(add,document),'attachment action does not match this page')
}
const compact=()=>{
 proofBar()
 check(frame().body.classList.contains('comparing')&&visible('#comparePane'),'expected side-by-side')
 for(const sel of ['.segment','#fit','#sourceNote','#stats','#delete','#undo','#redo','#reset'])
  check(!visible(sel),'unexpected control '+sel)
 for(const sel of ['[data-tool="move"]','[data-tool="rect"]','[data-tool="lasso"]','#mobileList','#scale','#plus','#minus'])
  check(visible(sel),'missing control '+sel)
}
try{
 const pages=examGroups()[0]
 check(pages?.length===4&&pages.every(p=>p.title.includes('合成样例')),'wrong fixture')
 desktopCommand('papers')
 await snap('papers')
 hit('.source-button')
 await snap('drop')
 hit('.modhead [data-do=close]')
 hit('.film-item')
 await until(loaded,'iframe load')
 check(current.id===pages[0].id&&!inExam(),'direct selection')
 proofBar()
 check(visible('.segment')&&visible('#fit')&&!visible('#comparePane'),'no attachment layout')
 openComparison(current)
 check(visible('#comparePane')&&frame().querySelector('#compareArt use').getAttribute('href')==='#blankSheet','compare retyped')
 hit('#marked',frame())
 check(!visible('#comparePane'),'close AI comparison via marked sheet')
 const initial=JSON.stringify(draft(current))
 hit('.exam-editor-bar .source-button')
 const sendFile=async encoded=>{
  const bytes=Uint8Array.from(atob(encoded),c=>c.charCodeAt(0))
  const dt=new DataTransfer()
  dt.items.add(new File([bytes],'数学单元练习.pdf',{type:'application/pdf'}))
  const input=$('#uploadPDF')
  input.files=dt.files
  input.dispatchEvent(new Event('change',{bubbles:true}))
  await until(()=>$('#linkPDF')||$('#pdfError')?.textContent,'mapping')
  check($('#linkPDF'),$('#pdfError')?.textContent)
 }
 await sendFile('__SPREAD__')
 check($('#pairStyle').value==='spread'&&$('#pairHalf1').value==='right'&&$('#pairPage3').value==='2','split')
 const row=$('#pairHalf1')
 row.value='left'
 row.dispatchEvent(new Event('change',{bubbles:true}))
 check($('#pairHint').classList.contains('warning'),'duplicate')
 row.value='right'
 row.dispatchEvent(new Event('change',{bubbles:true}))
 await snap('pairs')
 hit('#linkPDF')
 await until(()=>!busy,'attach timeout')
 check(!$('.dialog'),$('#pdfError')?.textContent||$('.dialog')?.textContent?.slice(0,120))
 await until(()=>loaded()&&frame().body.classList.contains('comparing'),'compare pdf load')
 const doc=frame()
 check(doc.querySelector('#compareArt use').getAttribute('href')==='#teacherSheet','teacher source')
 check(examPages(current).every(q=>q.teacher?.reliable),'reliable')
 check(JSON.stringify(draft(current))===initial,'draft changed')
 check(examPages(current).every(selectedTeacher)&&paperStart().teacher,'PDF originals should be selected on every page')
 await wait(2350)
 compact()
 check(!visible('#float'),'unrequested popup over original')
 await snap('compare')
 hit('.card',doc)
 check(visible('#float')&&visible('#confirm')&&!visible('#correctText'),'per-selection controls')
 doc.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}))
 check(!visible('#float'),'dismiss selection')
 const fitted=doc.querySelector('#paper').getBoundingClientRect().width
 hit('#plus',doc)
 await wait(180)
 const a=doc.querySelector('#scroll'),b=doc.querySelector('#comparePane')
 // Zoom can already have scrolled to the end. Force a real offset change.
 a.scrollTop=0
 await until(()=>!a.scrollTop&&!b.scrollTop,'reset scroll')
 await wait(120)
 const width=a.clientWidth
 a.scrollTop=120
 await until(()=>a.hasAttribute('data-scrolling')&&b.hasAttribute('data-scrolling')&&Math.abs(a.scrollTop-b.scrollTop)<3,'visible synced scroll thumbs')
 check(Math.abs(a.scrollTop-b.scrollTop)<3&&a.scrollTop>0,'scroll')
 b.scrollTop=65
 await wait(240)
 check(Math.abs(a.scrollTop-b.scrollTop)<3,'reverse scroll')
 await until(()=>!doc.querySelector('[data-scrolling]'),'idle scrollbars')
 check(a.clientWidth===width,'scrollbar width shift')
 check(doc.querySelectorAll('#compareLayer .box').length===2,'mirrored boxes')
 check(doc.querySelector('#paper').getBoundingClientRect().width>fitted,'zoom in')
 hit('#scale',doc)
 await wait(180)
 for(const sel of ['#paper','#comparePaper'])
  check(Math.abs(doc.querySelector(sel).getBoundingClientRect().width-fitted)<1,'fit width '+sel)
 const iframe=$('#editor'),originalWidth=iframe.style.width
 iframe.style.width='720px'
 await until(()=>editorWindow().innerWidth===720,'narrow width')
 compact()
 check(!visible('aside'),'drawer should start collapsed')
 hit('#mobileList',doc)
 check(visible('aside')&&visible('#cards .card'),'open narrow list')
 hit('#mobileList',doc)
 check(!visible('aside'),'close narrow list')
 await snap('compare-narrow')
 iframe.style.width=originalWidth
 await wait(260)
 check(JSON.stringify(draft(current))===initial,'zoom or resize changed draft')
 await flush()
 const beforeViewing=await request('library'),editedId=current.id
 desktopCommand('addPDF')
 check(!$('.pdf-controls,[data-do=usePDF],[data-do=useBlank],[data-do^="comparePage:"]'),'redundant original controls')
 hit('[data-do=editMapping]')
 check($('#saveAlignment').disabled,'unchanged source must not be resaved')
 hit('[data-do=cancelMapping]')
 hit('.source-pages .page-number:nth-child(3)')
 check(pdfSession.p.part===3&&current.id===editedId&&frame()===doc,'changing the scanned page replaced the editor')
 hit('.modhead [data-do=close]')
 check(selectedTeacher(current)&&examPages(current).filter(selectedTeacher).length===4,'viewing altered an original')
 await flush()
 const afterViewing=await request('library')
 check(beforeViewing.rev===afterViewing.rev&&JSON.stringify(beforeViewing.data)===JSON.stringify(afterViewing.data),'viewing wrote a source preference')
 // A change in confirmation alone must not offer to replace the selections.
 hit('.card .toggle',doc)
 check(draft(current)[0].ok&&!visible('#reset'),'confirmation treated as crop edit')
 hit('#undo',doc)
 check(JSON.stringify(draft(current))===initial,'undo confirmation')
 hit('.card .remove',doc)
 const edited=JSON.stringify(draft(current))
 check(draft(current).length===1&&visible('aside #reset'),'missing restore after removal')
 await snap('compare-edited')
 // The last confirmation hides the bulk action without moving the list.
 const bulk=doc.querySelector('#all')
 const headerLayout=()=>[doc.querySelector('.asideHeader').getBoundingClientRect().height,
  doc.querySelector('.asideHeader h2').getBoundingClientRect().top,
  doc.querySelector('#cards').getBoundingClientRect().top].join('/')
 const baseline=headerLayout()
 const checkHeader=(available,label)=>{
  const shown=bulk.getClientRects().length>0&&doc.defaultView.getComputedStyle(bulk).visibility==='visible'
  check(shown===available&&bulk.disabled!==available,'bulk action '+label)
  check(headerLayout()===baseline,'header shifted '+label)
 }
 checkHeader(true,'pending')
 hit('.card .toggle',doc)
 checkHeader(false,'confirmed')
 hit('#undo',doc)
 checkHeader(true,'unconfirmed')
 hit('.card .remove',doc)
 checkHeader(false,'empty')
 hit('#undo',doc)
 checkHeader(true,'restored')
 check(JSON.stringify(draft(current))===edited,'list after header checks')
 hit('#reset',doc)
 check(visible('[data-do=restorePicks]',document)&&JSON.stringify(draft(current))===edited,'reset without confirmation')
 hit('.modhead [data-do=close]')
 check(JSON.stringify(draft(current))===edited&&visible('#reset'),'cancelling reset modified the list')
 hit('#reset',doc)
 hit('[data-do=restorePicks]')
 await until(()=>!$('.dialog')&&!visible('#reset'),'reset confirmation')
 const restored=draft(current),original=JSON.parse(initial)
 check(restored.length===original.length&&restored.every((b,i)=>sameRegion(b,original[i])&&b.id===original[i].id&&!b.ok),'restored crops or identifiers changed')
 check(visible('#comparePane')&&doc.body.classList.contains('comparing'),'reset exited comparison')
 check(visible('#undo')&&!doc.querySelector('#undo').disabled,'reset was not applied')
 hit('#undo',doc)
 check(JSON.stringify(draft(current))===edited&&visible('#reset'),'undo should restore the edited list')
 hit('#undo',doc)
 await flush()
 check(JSON.stringify(draft(current))===initial&&!visible('#reset')&&visible('#comparePane'),'restore draft after reset')
 const firstId=current.id
 for(const dest of [firstId,pages[1].id,firstId]){
  const previous=frame()
  openEditor(dest)
  await until(()=>frame()!==previous&&loaded(),'reopen editor')
  compact()
 }
 desktopCommand('addPDF')
 await snap('manage')
 hit('[data-do="removePdf"]')
 hit('[data-do="detach"]')
 await until(()=>!busy&&loaded()&&!current.teacher,'detach')
 check(route==='spark'&&!selectedTeacher(current)&&examPages(current).filter(selectedTeacher).length===3,'other pages kept')
 proofBar()
 hit('.exam-editor-bar .source-button')
 await sendFile('__A4__')
 check($('#pairStyle').value==='full'&&$('#pairPage3').value==='4','A4 mapping')
 return 'OK'
}catch(e){return 'source test '+String(e.message).slice(0,125)+' '+String(e.line||'')}
