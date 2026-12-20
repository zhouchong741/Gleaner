// SHITI_QA only. Read-only copy with a four-page exam and a single-page exam.
const check=(ok,why)=>{if(!ok)throw Error(why)}
const wait=ms=>new Promise(done=>setTimeout(done,ms))
const until=async(test,why)=>{
 for(let i=0;i<240;i++){if(test())return;await wait(50)}
 throw Error(why)
}
const shot=async name=>{await wait(320);desktopSend('snapshot',{name});await wait(300)}
const visible=el=>!!el?.getClientRects().length&&getComputedStyle(el).visibility==='visible'
const hit=el=>{check(visible(el)&&!el.disabled,'missing or disabled control');el.click()}
const groups=examGroups(),multi=groups.find(g=>g.length===4),single=groups.find(g=>g.length===1)
const sender=request,revision=rev,original=JSON.stringify(data.pages)
let blocked=false
const frame=()=>$('#editor')?.contentDocument
const tool=selector=>$('.exam-editor-bar '+selector)
const back='[data-do="go:papers"]',preview='.proof-actions [data-do^="previewExam:"]'
const layout=()=>{
 const title=tool('h2.exam-name'),pager=tool('.page-picker')
 const parts=[tool(back),title,...(pager?[pager]:[]),tool(preview),tool('.proof-actions .output-pdf'),tool('.proof-actions .output-print')]
 const bar=$('.exam-editor-bar'),box=bar.getBoundingClientRect(),width=$('#view').clientWidth
 check(box.width<=width+1&&bar.scrollWidth<=bar.clientWidth+1,'bar overflow at '+width)
 let edge=box.left
 for(const el of parts){
  check(visible(el)&&!el.disabled,'missing proof control at '+width)
  const r=el.getBoundingClientRect()
  check(r.width>0&&r.left>=edge-1&&r.right<=box.right+1&&
   Math.abs(r.top+r.height/2-box.top-box.height/2)<2,'misaligned proof controls at '+width)
  if(el.scrollWidth>el.clientWidth+1)check(el===title&&getComputedStyle(el).textOverflow==='ellipsis',
   'unclipped proof content at '+width)
  edge=r.right
 }
}
const verify=p=>{
 const pages=examPages(p),pager=tool('.page-picker')
 check(current.id===p.id&&tool('h2.exam-name')?.textContent.trim()===p.title,'wrong proof title')
 check(!visible(frame().querySelector('#pageTitle')),'duplicate embedded title')
 if(pages.length===1)check(!pager,'pager on single page')
 else check(pager?.querySelectorAll('.page-number').length===pages.length&&
   pager.querySelector('.page-number[aria-current="page"]')?.dataset.do==='openPage:'+p.id,'wrong selected page')
 layout()
}
const resize=async p=>{
 const view=$('#view.spark'),title=tool('h2.exam-name')
 const width=view.style.width,children=[...title.childNodes]
 try{
  title.textContent='小学数学期末综合复习试卷'.repeat(5)
  for(const size of [800,620,588]){
   view.style.width=size+'px'
   check(Math.abs(view.clientWidth-size)<=1,'failed to resize editor')
   layout()
   if(size===588&&p===multi[0])await shot('proof-bar-narrow')
  }
 }finally{
  view.style.width=width
  title.replaceChildren(...children)
 }
}
const visit=async p=>{
 const before=frame(),target='[data-do="openPage:'+p.id+'"]'
 if(route==='papers'){
  const toggle=$('.exam-card[data-exam="'+p.id+'"] .exam-toggle')
  if(toggle.getAttribute('aria-expanded')!=='true')hit(toggle)
  hit($('.exam-film '+target))
 }else hit(tool('.page-number'+target))
 await until(()=>route==='spark'&&frame()!==before&&frame()?.body?.classList.contains('paired-review'),
   'editor not ready '+p.part)
 verify(p)
}
const previewAndBack=async p=>{
 const doc=frame()
 hit(tool(preview))
 await until(()=>!busy&&$('.mixed-preview .sheet-page'),'preview did not open')
 check($$('.mixed-preview .sheet-figure').length===examCount(examPages(p)),'wrong exam preview')
 hit($('.mixed-preview .modhead [data-do="close"]'))
 check(!$('.dialog')&&frame()===doc,'preview lost editor')
 verify(p)
 hit(tool(back))
 check(route==='papers'&&$('#papersList')&&!$('#editor'),'missing exam list')
}
try{
 check(groups.length===2&&multi&&single&&checked().length===11&&catalog.every(p=>p.teacher&&p.questions)&&!dirty,
   'wrong QA fixture')
 request=(op,...args)=>{
  if(!['library','layers','previewSources'].includes(op)&&!catalog.some(p=>op==='editor/'+p.id||op==='typeset/'+p.id)){
   blocked=true
   throw Error('unexpected request')
  }
  return sender(op,...args)
 }
 go('papers')
 await visit(multi[0])
 await shot('proof-bar')
 await resize(multi[0])
 for(const n of [4,2,3])await visit(multi[n-1])
 await previewAndBack(multi[2])
 await visit(single[0])
 await shot('proof-bar-single')
 await resize(single[0])
 await previewAndBack(single[0])
 check(!blocked&&!dirty&&!saving&&revision===rev&&JSON.stringify(data.pages)===original,'unexpected archive change')
 return 'OK'
}catch(e){return 'Proof bar '+String(e.message).slice(0,95)+' '+String(e.line||'')}
finally{request=sender}
