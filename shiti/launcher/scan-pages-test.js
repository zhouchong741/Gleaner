// SHITI_QA only. Read-only copy with four scans, one single-page exam and 11 questions.
const check=(ok,why)=>{if(!ok)throw Error(why)}
const wait=ms=>new Promise(done=>setTimeout(done,ms))
const until=async(test,why)=>{
 for(let i=0;i<200;i++){if(test())return;await wait(50)}
 throw Error(why)
}
const shot=async name=>{await wait(320);desktopSend('snapshot',{name});await wait(300)}
const visible=el=>!!el?.getClientRects().length
const hit=el=>{
 check(visible(el)&&!el.disabled,'missing or disabled button')
 el.click()
}
const groups=examGroups(),multi=groups.find(g=>g.length===4),single=groups.find(g=>g.length===1)
const sender=request,revision=rev,original=JSON.stringify(data.pages)
let blocked=false
const numbers=()=>$$('#view .page-number')
const turns=()=>$$('#view .page-turn')
const mode=view=>$('.exam-preview [data-do="examView:'+view+'"]')
const views=['识别正文','空白卷','扫描原卷']
const checkToolbar=(pages,stress=false)=>{
 const work=$('.exam-work'),bar=work.querySelector('.exam-toolbar')
 const title=bar?.querySelector('h2.exam-name')
 check(title?.textContent.trim()===pages[0].title,'missing toolbar title')
 const parts=[bar.querySelector('[data-do="go:papers"]'),title]
 if(pages.length>1)parts.push(bar.querySelector('.page-picker'))
 parts.push(bar.querySelector('.tabs'),bar.querySelector('[data-do^="openPage:"]'))
 const layout=()=>{
  const box=bar.getBoundingClientRect(),width=work.clientWidth
  let edge=box.left
  check(box.width<=width+1&&bar.scrollWidth<=bar.clientWidth+1,'toolbar overflow at '+width)
  for(const el of parts){
   check(visible(el),'missing toolbar control at '+width)
   const r=el.getBoundingClientRect()
   check(r.width>0&&r.left>=edge-1&&r.right<=box.right+1&&
     Math.abs(r.top+r.height/2-box.top-box.height/2)<2,'toolbar alignment at '+width)
   if(el.scrollWidth>el.clientWidth+1)check(el===title&&getComputedStyle(el).textOverflow==='ellipsis',
     'unclipped toolbar content at '+width)
   edge=r.right
  }
 }
 layout()
 if(!stress)return
 const width=work.style.width,children=[...title.childNodes]
 try{
  title.textContent='小学数学期末综合复习试卷'.repeat(5)
  for(const size of [800,620]){
   work.style.width=size+'px'
   check(Math.abs(work.clientWidth-size)<=1,'failed to resize viewer')
   layout()
  }
 }finally{
  work.style.width=width
  title.replaceChildren(...children)
 }
}
const checkActions=(p,pages,index)=>{
 const expected=['go:papers','openPage:'+p.id,...views.map(view=>'examView:'+view)]
 if(pages.length>1){
  const page=q=>q?'examPage:'+q.id:'noop'
  expected.push(page(pages[index-1]),...pages.map(page),page(pages[index+1]))
 }
 const controls=$$('.exam-work :is(button,[data-do],[role="button"],a[href])')
 const actual=controls.map(el=>el.dataset.do).sort()
 check(actual.length===expected.length&&expected.sort().every((action,i)=>action===actual[i])&&
   controls.every(el=>visible(el)&&el.disabled===(el.dataset.do==='noop')),
   'unexpected viewer controls on page '+p.part)
}
const verify=async(p,view='扫描原卷')=>{
 const sheet=$('.exam-preview .exam-sheet')
 check(inExam()&&visible(sheet)&&$$('.exam-sheet').length===1&&!$('.exam-jump'),
   'expected a single visible sheet')
 check(focus.page===p.id&&sheet.dataset.page===p.id&&mode(view)?.classList.contains('chosen')&&
   sheet.querySelector('[data-do^="openPage:"]')?.dataset.do==='openPage:'+p.id,'page or action mismatch '+p.part)
 const pages=examPages(p),index=pages.indexOf(p)
 checkActions(p,pages,index)
 checkToolbar(pages)
 if(pages.length===1){
  check(!$('#view .page-picker,.page-number,.page-turn'),'pager on single scan')
 }else{
  const tabs=numbers(),[prev,next]=turns()
  check(tabs.length===pages.length&&turns().length===2&&tabs.every((tab,i)=>
   tab.textContent.trim()===String(pages[i].part)&&tab.matches('[aria-current="page"]')===(i===index)),
   'page order or current number '+p.part)
  check(prev.disabled===(index===0)&&next.disabled===(index===pages.length-1),'arrow state '+p.part)
  const row=[prev,...tabs,next].map(el=>el.getBoundingClientRect())
  check(row.every((r,i)=>r.width>0&&Math.abs(r.top+r.height/2-row[0].top-row[0].height/2)<2&&
    (!i||r.left>=row[i-1].right-1)),'pager not horizontal')
 }
 if(view==='空白卷'){
  const use=sheet.querySelector('.sheet-img use')
  check(use?.getAttribute('href')==='#'+(selectedTeacher(p)?'teacherSheet':'blankSheet')+p.id,
    'wrong blank sheet '+p.part)
 }else{
  const img=sheet.querySelector('img'),file=view==='扫描原卷'?'original.jpg':'preview.jpg'
  check(img?.src.includes('/'+p.id+'/'+file),'wrong scan '+p.part)
  await until(()=>img.complete&&img.naturalWidth>0,'image failed to load '+p.part)
 }
}
const cycleViews=async p=>{
 for(const view of views){
  hit(mode(view))
  await verify(p,view)
  if(p===multi[2]&&view==='空白卷')await shot('scan-pages-blank')
 }
}
const openScans=async pages=>{
 const card=$('#papersList .exam-card[data-exam="'+pages[0].id+'"]')
 const trigger=card.querySelector('.more-trigger')
 check(visible(trigger)&&['previewExam','exportExam','printExam'].every(op=>
   visible(card.querySelector('.paper-output [data-do="'+op+':'+pages[0].id+'"]'))),'missing paper actions')
 trigger.scrollIntoView({block:'center'})
 hit(trigger)
 hit(card.querySelector('.more-list [data-do^="viewScans:"]'))
 await verify(pages[0])
 checkToolbar(pages,true)
}
try{
 check(groups.length===2&&multi&&single&&catalog.every(p=>p.questions&&p.teacher)&&
   checked().length===11&&!dirty,'wrong QA fixture')
 request=(op,...args)=>{
  if(!['library','layers','previewSources'].includes(op)&&!catalog.some(p=>op==='editor/'+p.id||op==='typeset/'+p.id)){
   blocked=true
   throw Error('unexpected request')
  }
  return sender(op,...args)
 }
 go('papers')
 await openScans(multi)
 await cycleViews(multi[0])
 hit(numbers()[3])
 await verify(multi[3])
 await cycleViews(multi[3])
 hit(turns()[0])
 await verify(multi[2])
 await shot('scan-pages')
 await cycleViews(multi[2])
 hit(numbers()[0])
 await verify(multi[0])
 hit(turns()[1])
 await verify(multi[1])
 await cycleViews(multi[1])
 hit($('.exam-sheet [data-do^="openPage:"]'))
 await until(()=>route==='spark'&&current?.id===multi[1].id&&
   $('#editor')?.contentDocument?.querySelector('#pageTitle')?.textContent===pageName(multi[1]),
   'editor did not open the selected scan')
 hit($('.exam-editor-bar [data-do="go:papers"]'))
 await openScans(single)
 await cycleViews(single[0])
 await shot('scan-pages-single')
 check(!blocked&&!dirty&&!saving&&rev===revision&&JSON.stringify(data.pages)===original,
   'unexpected request or archive change')
 return 'OK'
}catch(e){return 'Scan pages '+String(e.message).slice(0,90)+' '+String(e.line||'')}
finally{request=sender}
