// SHITI_QA only. Use a private copy of the 5-page library with its local matches.
const check=(ok,why)=>{if(!ok)throw Error(why)}
const wait=ms=>new Promise(done=>setTimeout(done,ms))
const until=async(test,why)=>{
 for(let i=0;i<400;i++){if(test())return;await wait(60)}
 throw Error(why)
}
const hit=sel=>{
 const el=$(sel)
 check(el&&!el.disabled,'missing '+sel)
 el.click()
}
const snapshot=async name=>{await wait(320);desktopSend('snapshot',{name});await wait(300)}
const setting=selector=>{
 hit('[data-do="quizSettings"]')
 hit(selector)
 hit('[data-do="applyQuizSettings"]')
}
const send=shitiPreparePrint,finish=shitiFinishPrint,read=request,revision=rev
const pages=()=>$$('#preview .sheet-page')
const figures=()=>$$('#preview .sheet-figure')
const sources=()=>figures().map(el=>el.querySelector('use').getAttribute('href'))
// Compare full pages including crop bounds, positions, text and page breaks.
// Only generated clip IDs and the on-screen selection outline may differ.
const signature=root=>Array.from(root.querySelectorAll('.sheet-page'),page=>{
 const copy=page.cloneNode(true)
 copy.querySelector('.quiz-marker')?.remove()
 copy.querySelector('.is-current')?.classList.remove('is-current')
 return copy.outerHTML.replace(/clip\d+/g,'clip')
}).join('')
let jobs=[],saved=false
const verify=()=>{
 check(figures().length===11&&$('#count').textContent.includes(pages().length+' 页'),'preview count')
 for(const page of pages()){
  const bounds=page.getBoundingClientRect(),seen=[]
  for(const fig of page.querySelectorAll('.sheet-figure')){
   // Nested SVG bounds can include the original, uncropped source in WebKit.
   const m=fig.parentNode.getScreenCTM()
   const x=m.e+fig.x.baseVal.value*m.a,y=m.f+fig.y.baseVal.value*m.d
   const r=x+fig.width.baseVal.value*m.a,b=y+fig.height.baseVal.value*m.d
   check(x<r&&y<b&&x>=bounds.left-1&&y>=bounds.top-1&&r<=bounds.right+1&&b<=bounds.bottom+1,'clipped figure')
   check(seen.every(q=>r<=q.x||b<=q.y||x>=q.r||y>=q.b),'overlapping figures')
   seen.push({x,y,r,b})
  }
 }
 const expected=signature($('#preview'))
 for(const pdf of [false,true]){
  jobs=[]
  hit(pdf?'#pdfExport':'#print')
  $('.print-check [data-do="continueOutput"]')?.click()
  check(jobs.length===1&&jobs[0].pdf===pdf&&jobs[0].html===expected,'preview mismatch '+(pdf?'PDF':'print'))
 }
}
try{
 check(catalog.length===5&&checked().length===11&&!dirty,'need the 11-question QA copy')
 request=(path,...args)=>{
  check(path==='previewSources'||path==='library'||path==='layers'||catalog.some(p=>path==='typeset/'+p.id),'unexpected request')
  return read(path,...args)
 }
 // Intercept both actual buttons before native dispatch. Never forward a print.
 shitiPreparePrint=(boxes,options,pdf)=>{
  const t=document.createElement('template')
  t.innerHTML=printMarkup(boxes,options)
  check(!t.content.querySelector('.quiz-marker,.is-current,.quiz-inline,button'),'printed controls or selection')
  jobs.push({pdf,html:signature(t.content)})
 }
 desktopCommand('quiz')
 await until(()=>!$('.loading-sources')&&$('#print')&&!$('#print').disabled,'load originals')
 hit('[data-do="quizSettings"]')
 check($('#space').value==='0'&&!$('#answers').checked&&!$('#showNumber').checked,'default settings')
 hit('.dialog [data-do="close"]')
 const original=sources(),baseline=signature($('#preview')),pane=$('.quiz-paper')
 check(original.length===11&&original.every((s,i)=>s==='#teacherSheet'+get(quiz.keys[i]).pid),'original order')
 check(pages().length===2&&!$('#preview').textContent.includes('请完成下列题目'),'compact layout')
 let groups=$$('#preview [data-question]')
 check(groups.length===11&&groups.every((g,i)=>Number(g.dataset.question)===i+1&&g.contains(figures()[i])),'question sequence')
 verify()
 await snapshot('compact-first')
 // Compare both panes in CSS pixels, including a short, wide scan. At small
 // scales the active switch moves to the toolbar, outside the sheet.
 const workspace=$('#view.quiz>.content')
 for(const width of [1160,1102,940,800,622,560]){
  workspace.style.width=width+'px'
  await wait(70)
  for(const zoom of [70,100,160]){
   setQuizZoom(zoom)
   $$('.quiz-pick .quiz-locate')[1].click()
   await wait(40)
   const bar=$('.quiz-toolbar'),side=$('.quiz-sidebar'),dock=$('.quiz-inline')
   const control=dock.querySelector('[data-mode="ai"]').getBoundingClientRect()
   check(bar.scrollWidth<=bar.clientWidth+1&&side.scrollWidth<=side.clientWidth+1&&
    control.height<30&&control.right<=bar.getBoundingClientRect().right+1,'quiz overflow '+width+'/'+zoom)
   const frame=()=>[$('.quiz-marker'),$('.quiz-pick.is-current'),$('#preview [data-question="3"]')].flatMap(el=>{
    if(el.hasAttribute('data-question')){
     const m=el.getScreenCTM()
     return [m.e,m.f,m.d*Number(el.dataset.frameHeight)]
    }
    const r=el.getBoundingClientRect()
    return [r.x,r.y,r.height]
   })
   const before=frame()
   for(const mode of ['ai','original']){
    hit('.quiz-inline [data-mode="'+mode+'"]')
    const after=frame()
    check(before.every((x,i)=>Math.abs(x-after[i])<1.1),'unstable frame '+width+'/'+zoom)
    check(pages().length===2&&quizRows[1].mode===mode,'source or page count')
   }
  }
 }
 workspace.style.removeProperty('width')
 setQuizZoom(100)
 await wait(90)
 check(signature($('#preview'))===baseline,'responsive layout changed print')
 pane.scrollTop=pane.scrollHeight
 await snapshot('compact-last')

 groups=$$('#preview [data-question]')
 const right=groups.findIndex((g,i)=>i>0&&g.parentNode===groups[i-1].parentNode&&g.getScreenCTM().e>groups[i-1].getScreenCTM().e)
 check(right>0,'no paired short questions')
 $$('.quiz-pick .quiz-locate')[right].click()
 await until(()=>{
  const mark=$('#preview .quiz-marker'),frame=pane.getBoundingClientRect(),rect=mark?.getBoundingClientRect()
  return rect&&groups[right].contains(mark)&&rect.left>=frame.left+frame.width*.46&&rect.right<=frame.right+1&&
   rect.top>=frame.top-1&&rect.bottom<=frame.bottom+1
 },'right question highlight')
 verify()
 await snapshot('compact-pair')
 let previous=baseline
 for(const value of ['60','120','0']){
  hit('[data-do="quizSettings"]')
  const space=$('#space')
  space.value=value
  space.dispatchEvent(new Event('change',{bubbles:true}))
  hit('[data-do="applyQuizSettings"]')
  check(quiz.space===Number(value)&&signature($('#preview'))!==previous,'spacing '+value)
  previous=signature($('#preview'))
  verify()
 }
 check(previous===baseline,'spacing reset')
 const text=$('#preview').textContent
 setting('#showNumber')
 check(quiz.showNumber&&$('#preview').textContent!==text,'original numbers')
 verify()
 setting('#showNumber')
 setting('#answers')
 check(pages().length>2&&pages()[2].textContent.includes('参考答案'),'answer appendix')
 verify()
 setting('#answers')
 hit('#quizSources [data-mode="ai"]')
 const ai=sources()
 check(ai.every(s=>!s.startsWith('#teacherSheet')),'AI sources')
 verify()
 hit('.quiz-pick [data-mix-index="0"] [data-mode="original"]')
 check(sources().every((s,i)=>s===(i?ai[i]:original[0])),'mixed order')
 verify()
 hit('#quizSources [data-mode="original"]')
 check(signature($('#preview'))===baseline,'restore original')

 // The QA renderer writes each branch to a separate file before system panels.
 shitiFinishPrint=ok=>{saved=ok;finish(ok)}
 shitiPreparePrint=send
 for(const selector of ['#pdfExport','#print']){
  saved=false
  hit(selector)
  $('.print-check [data-do="continueOutput"]')?.click()
  await until(()=>!shitiPrintJob,'output timeout '+selector)
  check(saved&&!$('.dialog')&&rev===revision&&!dirty,'output failed or archive changed '+selector)
 }
 return 'OK'
}catch(e){return 'Compact quiz '+String(e.message).slice(0,85)+' '+String(e.line||'')}
finally{shitiPreparePrint=send;shitiFinishPrint=finish;request=read}
