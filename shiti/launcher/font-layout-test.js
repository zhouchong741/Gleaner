// SHITI_QA only. Use the private five-page archive copy, SHITI_QA_PDF and
// SHITI_QA_PRINT_PDF. Print.m captures both paths before any system panel.
const read=request,finish=shitiFinishPrint,payload=shitiPrintPayload,revision=rev
const pause=ms=>new Promise(done=>setTimeout(done,ms))
let failure='',blocked=false,saved=false,captured=false,diagram=''
const check=(ok,label)=>{if(!ok){failure=label;throw Error(label)}}
const until=async(test,label)=>{
 for(let i=0;i<600;i++){if(test())return;await pause(60)}
 check(false,label)
}
const hit=selector=>{
 const button=$(selector)
 check(button&&!button.disabled,'unavailable control')
 button.click()
}
const cases=[
 {id:'5',topic:'七巧板图形',lines:4},
 {id:'6',topic:'乘法与估算',lines:1},
 {id:'8',topic:'减法的应用',lines:2}
]
const pages=()=>$$('#preview .sheet-page')
const cells=()=>$$('#preview [data-question]')
const layerID=i=>cells()[i].querySelector('.sheet-figure use').getAttribute('href').slice(1)
const frames=()=>{
 const sheets=pages(),pane=$('.quiz-paper')
 const boxes=cells().flatMap(el=>{
  const m=el.getScreenCTM()
  return [sheets.indexOf(el.closest('.sheet-page')),m.e,m.f,m.a*Number(el.dataset.span),m.d*Number(el.dataset.frameHeight)]
 })
 const marker=$('#preview .quiz-marker').getBoundingClientRect()
 return [sheets.length,pane.scrollTop,pane.scrollLeft,$('.quiz-sidebar').scrollTop,
  marker.left,marker.top,marker.width,marker.height,...boxes]
}
const stable=before=>{
 const after=frames()
 check(after.length===before.length&&after[0]===before[0]&&after.every((v,i)=>
   i>=8&&(i-8)%5===0?v===before[i]:Math.abs(v-before[i])<1.1),'question, neighbor or page shifted')
}
const condensed=s=>s.replace(/\s+/gu,'')
// Each selected exercise still counts once. Its AI print layer must include
// all and only the enclosed sibling prompts, with one shared illustration.
function checkParts(){
 const i=quizRows.findIndex(r=>r.b.kind==='manual'&&r.b.id==='5-1'&&r.p.part===4)
 check(i>=0,'missing multi-part fixture')
 const {p,b}=quizRows[i]
 const group=selectedParts(p,b)
 check(group.map(q=>q.id).join(',')==='5-1,5-2,5-3','wrong selected parts')
 const original=p.original.querySelectorAll(':scope > svg')
 const prompt=svg=>condensed(Array.from(svg.querySelectorAll('text'))
  .filter(t=>!t.closest('.origNum')).map(t=>t.textContent).join(''))
 const expected=group.map(q=>prompt(original[p.questions.indexOf(q)]))
 const card=$$('.quiz-pick').find(n=>n.querySelector('input').dataset.key===b.key)
 check(expected.every(text=>text&&condensed(card.querySelector('.quiz-summary').textContent).includes(text)),'incomplete summary')
 const actual=document.getElementById(layerID(i))
 const children=actual.querySelectorAll(':scope > svg')
 check(children.length===3&&actual.querySelectorAll('[data-ai-figure]').length===1,'wrong layer contents')
 group.forEach((q,j)=>{
  check(prompt(children[j])===expected[j],'prompt changed')
  check(children[j].querySelector('.origNum')?.textContent==='('+(j+1)+')','part label')
  check(meta(b).answer.includes(q.answer)&&meta(b).explain.includes(q.explain),'missing part in appendix')
 })
 const count=box=>document.getElementById(aiPrintItem(p,box).printLayer).querySelectorAll(':scope > svg').length
 check(count({...b,h:group[2].y-b.y+1})===2,'partial third prompt')
 check(count({...b,h:group[1].y-b.y})===1,'single prompt expanded')
 check(count({...b,kind:'ai'})===1,'automatic box expanded')
 check(count({...b,poly:[[0,0],[1,0],[1,1]]})===1,'lasso expanded')
 check(count({...b,y:0,h:b.y+b.h,w:900,x:0})===3,'unrelated question included')
 check(aiPrintItem(p,b).printLayer===actual.id,'multi-part layer cache collision')
 return actual
}
const copy=document.createElement('div')
copy.style.cssText='position:fixed;top:0;left:0;visibility:hidden;pointer-events:none'
// WebKit does not reliably measure text under <defs>. Measure the exact cloned
// question at its own scale, allowing a small overhang for font ascenders.
async function inspect(test){
 const {id,page,index,question}=test
 const ref=layerID(index),layer=document.getElementById(ref)
 check(ref.startsWith('aiPrintQuestion')&&$('#art').contains(layer),'missing AI layer '+id)
 check(layer.querySelectorAll(':scope > svg').length===1,'cross-question content '+id)
 const svg=layer.querySelector(':scope > svg').cloneNode(true)
 check(svg.dataset.hanFont==='Kaiti SC','Chinese font '+id)
 if(id!=='5')check(svg.dataset.digitFont==='SimSong','digit font '+id)
 const original=page.original.querySelectorAll(':scope > svg')[question]
 const expected=Array.from(original.querySelectorAll('text')).filter(t=>!t.closest('.origNum')).map(t=>t.textContent).join('')
 const rows=Array.from(svg.querySelectorAll('g.ai-line'))
 check(rows.length===test.lines,'line count '+id)
 check(condensed(expected)&&condensed(rows.map(line=>line.textContent).join(''))===condensed(expected),'transcription '+id)
 const box=svg.viewBox.baseVal
 check(box.width>0&&box.height>0,'viewBox '+id)
 svg.style.cssText='display:block;width:'+box.width+'px;height:'+box.height+'px;max-width:none'
 copy.replaceChildren(svg)
 await document.fonts.ready
 const area=svg.getBoundingClientRect(),bounds=rows.map(row=>row.getBoundingClientRect())
 for(const [i,r] of bounds.entries()){
  check(r.width>area.width*.12&&r.height>area.width*.013&&r.height<area.width*.085,'line scale '+id)
  check(r.left>=area.left-r.height*.25&&r.right<=area.right+r.height*.25&&
   r.top>=area.top-r.height*.25&&r.bottom<=area.bottom+r.height*.25,'line clipped '+id)
  check(!i||bounds[i-1].bottom<=r.top+1,'overlapping lines '+id)
 }
 const pictures=svg.querySelectorAll('image')
 check(pictures.length===(id==='5'?1:0),'unexpected image count '+id)
 if(id==='5'){
  const pic=pictures[0],r=pic.getBoundingClientRect()
  diagram=pic.getAttribute('href')
  check(pic.hasAttribute('data-ai-figure')&&diagram?.startsWith('data:image/png;base64,'),'missing diagram')
  check(r.left>area.left+area.width*.55&&r.right<=area.right+1&&r.width>area.width*.14&&
   r.height>area.height*.45&&r.top>=area.top-1&&r.bottom<=area.bottom+1,'diagram bounds')
  check(bounds.every(line=>line.right<=r.left+1||line.top>=r.bottom||line.bottom<=r.top),'diagram overlaps text')
  const image=new Image()
  image.src=diagram
  await image.decode()
  check(image.naturalWidth>80&&image.naturalHeight>80&&image.naturalWidth<box.width*.6&&
   image.naturalHeight<box.height*1.2,'diagram missing or includes full page')
 }
 copy.replaceChildren()
}
try{
 check(catalog.length===5&&checked().length===11&&!dirty,'need the historical 11-question archive copy')
 request=(path,...args)=>{
  if(path!=='library'&&path!=='layers'&&path!=='previewSources'&&!catalog.some(p=>path==='typeset/'+p.id)){
   blocked=true
   check(false,'unexpected request')
  }
  return read(path,...args)
 }
 document.body.append(copy)
 // Go straight to the correction dialog on a cold start. Typing before
 // the local match finishes must neither drop the edit nor save it.
 const prior=current
 current=pageFor(checked().find(b=>b.id==='5'&&meta(b).topic==='七巧板图形'))
 await editText('5')
 const input=$('.fix-fields input')
 input.value+='试排123'
 input.dispatchEvent(new Event('input',{bubbles:true}))
 await until(()=>$('#workSheet [data-ai-figure]')&&$('#workSheet').textContent.includes('试排123'),'cold correction preview')
 check(input.value.endsWith('试排123')&&!dirty,'correction input overwritten')
 closeDialog()
 current=prior
 // Omit the profile from test screenshots and captured PDFs. These are
 // transient quiz options, never changes to the loaded archive.
 quiz={...cloneFrom(),name:''}
 desktopCommand('quiz')
 $('.profile-name').textContent='同学'
 await until(()=>!$('.loading-sources')&&$('#print')&&!$('#print').disabled,'loading local sources')
 check(pages().length===2&&cells().length===11,'initial A4 layout')
 for(const test of cases){
  const matches=quiz.keys.map(get).filter(b=>String(b.id)===test.id&&meta(b).topic===test.topic)
  check(matches.length===1,'sample missing or ambiguous '+test.id)
  const b=matches[0]
  test.page=pageFor(b)
  test.index=quiz.keys.indexOf(b.key)
  test.question=test.page.questions.findIndex(q=>q.id===b.id)
  check(layerID(test.index)==='teacherSheet'+test.page.id,'original source '+test.id)
 }
 for(const test of cases){
  $$('.quiz-pick .quiz-locate')[test.index].click()
  await pause(160)
  const before=frames()
  check(cells()[test.index].querySelector('.quiz-marker'),'question focus '+test.id)
  hit('.quiz-inline [data-mode="ai"]')
  await pause(140)
  stable(before)
  await inspect(test)
  hit('[data-do="quizSettings"]')
  check($('.quiz-font-info').textContent.includes('楷体')&&$('.quiz-font-info').textContent.includes('简宋'),'font info')
  hit('.quiz-settings [data-do="close"]')
  if(test.id==='5'){
   // Exercise the same reflow used by a legacy correction of a different
   // length without changing the archive or its in-memory corrections.
   const corrected=correctedSheet(test.page)
   const svg=corrected.querySelectorAll(':scope > svg')[test.question]
   const text=Array.from(svg.querySelectorAll('text')).find(t=>!t.closest('.origNum'))
   text.textContent+='新题123'
   displayTypography(corrected,test.page)
   const face=word=>Array.from(svg.querySelectorAll('tspan')).find(n=>n.textContent.includes(word))?.getAttribute('font-family')
   check(face('新题')?.startsWith('"Kaiti SC"')&&face('123')?.startsWith('"SimSong"'),'corrected fonts')
   check(svg.querySelectorAll('[data-ai-figure]').length===1,'corrected diagram')
  }
  desktopSend('snapshot',{name:'font-ai-'+test.id})
  await pause(350)
  hit('.quiz-inline [data-mode="original"]')
  await pause(140)
  stable(before)
  check(layerID(test.index)==='teacherSheet'+test.page.id,'restore source '+test.id)
 }
 const before=frames()
 hit('#quizSources [data-mode="ai"]')
 await pause(180)
 stable(before)
 for(const test of cases)await inspect(test)
 const group=checkParts()
 check(!blocked&&!dirty&&rev===revision,'archive changed or unexpected request')
 // Verify that each actual native renderer receives the same text layers
 // and the cropped PNG, not a temporary URL or an on-screen switch.
 shitiPrintPayload=()=>{
  const job=payload()
  captured=job.count===2&&job.html.includes(diagram)&&job.html.includes(group.outerHTML)&&cases.every(t=>job.html.includes('id="'+layerID(t.index)+'"'))&&
   !job.html.includes('quiz-marker')&&!job.html.includes('quiz-inline')&&!job.html.includes(apiRoot)
  return job
 }
 shitiFinishPrint=ok=>{saved=ok;finish(ok)}
 for(const button of ['#pdfExport','#print']){
  saved=captured=false
  hit(button)
  await until(()=>!shitiPrintJob,'native output timeout')
  check(captured&&saved&&!$('.dialog'),'native output '+button)
 }
 check(!blocked&&!dirty&&rev===revision,'unexpected write or remote operation')
 return 'OK'
}catch(e){
 // Never log a user string, local URL, exception message or image data.
 return 'Font layout '+(failure||'unexpected error')+' line '+Number(e.line||0)
}finally{
 request=read;shitiFinishPrint=finish;shitiPrintPayload=payload;copy.remove()
}
