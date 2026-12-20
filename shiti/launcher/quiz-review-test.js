// Run twice in the QA bundle with an isolated copy containing a flagged
// illustration and a linked original. No print, scan or paid requests.
const check=(ok,why)=>{if(!ok)throw Error(why)}
const wait=ms=>new Promise(done=>setTimeout(done,ms))
const until=async(test,why)=>{
 for(let i=0;i<360;i++){if(test())return;await wait(65)}
 throw Error(why)
}
const hit=sel=>{
 const el=$(sel)
 check(el&&!el.disabled,'missing '+sel)
 el.click()
}
const shot=async name=>{await wait(360);desktopSend('snapshot',{name});await wait(350)}
const input=key=>'.quiz-pick input[data-key="'+key+'"]'
const card=key=>$(input(key)).closest('.quiz-pick')
const order=()=>$$('.quiz-pick input').map(n=>n.dataset.key)
const button=action=>'[data-do="'+action+'"]'
const more=action=>{hit('.quiz .more-trigger');hit(button(action))}
const idle=()=>!busy&&!saving&&!dirty&&!$('.loading-sources')
const sender=request
try{
 request=(path,...args)=>{
  check(['save','layers','previewSources','library'].includes(path)||path.startsWith('typeset/'),'unexpected '+path)
  return sender(path,...args)
 }
 const revision=rev
 desktopCommand('quiz')
 await until(()=>idle()&&$('#preview .sheet-page')&&!$('#print').disabled,'quiz')
 const start=order(),keys=quiz.keys.slice()
 check(start.length>3&&String(keys)===String(start),'initial')
 hit('#quizSources [data-mode="ai"]')
 const index=quizRows.findIndex(r=>r.original&&r.warning?.includes('图中信息'))
 check(index!==-1,'need flagged illustration')
 const target=keys[index],row=()=>quizRows.find(r=>r.b.key===target)
 const review=()=>card(target).querySelector('.review-link')
 const saved=Object.values(data.pages).some(p=>Object.keys(p.printReviews||{}).length)
 if(saved){
  check(reviewConfirmed(row())&&review()?.classList.contains('reviewed'),'missing acknowledgement after restart')
  review().click()
  hit(button('confirmReview'))
  await until(()=>idle()&&!$('.quiz-review'),'undo')
  check(!reviewConfirmed(row())&&card(target).querySelector('.mix-note'),'undo warning')
  return 'OK'
 }
 const before=JSON.stringify({notes:data.notes,corrections:data.corrections})
 more('shuffle')
 check(String(quiz.keys)!==String(keys),'shuffle')
 more('shuffle')
 const remove=keys.find(k=>k!==target)
 hit(input(remove))
 $('#quizSearch').value=row().p.title
 $('#quizSearch').dispatchEvent(new Event('input',{bubbles:true}))
 hit('.quiz .more-trigger')
 await shot('order-menu')
 hit(button('restoreQuizOrder'))
 check(String(order())===String(start)&&String(quiz.keys)===String(keys.filter(k=>k!==remove)),'restore filtered subset')
 check($('#quizSearch').value===row().p.title&&!$(input(remove)).checked,'filter and deselection')
 check(quizRows.every(r=>r.mode==='ai'),'lost chosen source')
 $('#quizSearch').value=''
 $('#quizSearch').dispatchEvent(new Event('input',{bubbles:true}))
 hit(input(remove))
 check(String(quiz.keys)===String(keys),'reselection order')
 card(target).querySelector('.quiz-locate').click()
 revealQuizPick(card(target))
 await wait(300)
 check(review()&&mixNote(row())&&!$('#preview').textContent.includes('请核对题面'),'missing prompt or printed warning')
 check(!$('.quiz-paper .review-link')||$('.quiz-paper .review-link').closest('.quiz-floats'),'control in print')
 check(!printMarkup(quizPlan.boxes,quizPlan.options).includes('请核对题面'),'printed warning')
 await shot('before-review')
 review().click()
 check($('#reviewReference use').getAttribute('href').startsWith('#teacherSheet'),'reference')
 check($('#reviewChosen use').getAttribute('href')==='#'+row().ai.printLayer,'wrong print layer')
 await shot('review')
 if($(button('expandReview')).getClientRects().length){
  const width=$('#reviewChosen').clientWidth
  hit(button('expandReview'))
  check($('#reviewChosen').clientWidth>width*1.9,'enlarged view')
  hit(button('expandReview'))
  check($('#reviewChosen').clientWidth===width,'comparison view')
 }
 hit(button('toggleScan'))
 check($('#reviewReference use').getAttribute('href').startsWith('#markedSheet'),'missing scan')
 hit(button('useOther'))
 check(row().mode==='original'&&!reviewConfirmed(row())&&rev===revision,'source switch acknowledged')
 hit('.quiz-pick [data-mix-index="'+index+'"] [data-mode="ai"]')
 const other=quizRows.findIndex((r,i)=>i!==index&&!mixNote(r))
 check(other>=0&&!$('.pending-count').hidden,'pending count')
 const extra=quizRows[other],question=findQ(extra.b.id,extra.p.id),oldDoubt=question.doubt
 question.doubt='测试另一道配图待核对题'
 refreshQuiz()
 check(!!mixNote(quizRows[other]),'second warning')
 const toolbar=$('.quiz-toolbar')
 check(toolbar.scrollWidth<=toolbar.clientWidth+1,'review count overflow')
 hit(button('reviewPending'))
 const first=$('#mod-title').textContent
 hit(button('nextReview'))
 check($('#mod-title').textContent!==first,'batch navigation')
 hit(button('prevReview'))
 check($('#mod-title').textContent===first,'previous warning')
 hit(button('reviewBack'))
 check(!$('.dialog')&&rev===revision,'batch cancel')
 const send=shitiPreparePrint,jobs=[]
 try{
  shitiPreparePrint=(items,options,pdf)=>jobs.push({pdf,items})
  hit('#pdfExport')
  check(!jobs.length&&$('.print-check')&&$$('.check-item').length>=2,'export warning')
  hit(button('continueOutput'))
  check(jobs.length===1&&jobs[0].pdf&&rev===revision&&!reviewConfirmed(row()),'bypass saved review')
  const edge=row().ai.x
  row().ai.x=901
  hit('#pdfExport')
  check($('.print-check .blocked')&&!$(button('continueOutput')),'crop outside page')
  hit('.print-check .modfoot [data-do="close"]')
  row().ai.x=edge
  row().ai.empty=true
  hit('#print')
  check($('.print-check .blocked')&&!$(button('continueOutput')),'empty item bypass')
  hit('.print-check .blocked')
  check(!$(button('confirmReview')),'empty item confirmed')
  hit(button('reviewBack'))
  hit('.print-check .modfoot [data-do="close"]')
  row().ai.empty=false
  hit('#print')
  hit('[data-review-index="'+index+'"]')
  check($(button('confirmReview')).textContent.includes('下一题'),'expected multiple warnings')
  hit(button('confirmReview'))
  await until(()=>idle()&&$('.quiz-review')&&reviewConfirmed(row()),'batch save')
  check(!reviewConfirmed(quizRows[other])&&$('#mod-title').textContent!=='核对题面 · 第 '+(index+1)+' 题','advance after confirm')
  hit(button('reviewBack'))
  check(reviewConfirmed(row())&&$('.print-check')&&jobs.length===1,'auto printed')
  hit(button('continueOutput'))
  check(jobs.length===2&&!jobs[1].pdf&&!$('.dialog'),'resume print')
 }finally{shitiPreparePrint=send;question.doubt=oldDoubt;refreshQuiz()}
 await until(()=>idle()&&!$('.dialog'),'confirmation')
 check(!mixNote(row())&&review().classList.contains('reviewed')&&rev===revision+1,'not saved')
 check(before===JSON.stringify({notes:data.notes,corrections:data.corrections}),'notes changed')
 const record=row()
 check(!reviewConfirmed({...record,b:{...record.b,x:record.b.x+1}}),'crop invalidation')
 check(reviewConfirmed({...record,p:{...record.p,title:'改名',part:7,pageVersion:'changed'}}),'rename invalidation')
 check(!reviewConfirmed({...record,p:{...record.p,body:'changed'}}),'new scan')
 check(!reviewConfirmed({...record,p:{...record.p,teacher:{...record.p.teacher,version:'changed'}}}),'new original')
 const questions=record.p.questions.map(q=>({...q,reviewDigest:'changed'}))
 check(!reviewConfirmed({...record,p:{...record.p,questions}}),'new question')
 const legacy=clone(state(record.p)),stamps=legacy.printReviews[record.b.studyId]
 const fields=JSON.parse(stamps.ai)
 fields[0]='a'.repeat(64)
 stamps.ai=JSON.stringify(fields)
 upgradePrintReviews(record.p,legacy)
 check(stamps.ai===reviewStamp(record),'legacy review migration')
 check(!reviewConfirmed({...record,b:{...record.b,studyId:newStudyId()}}),'identity reuse')
 await shot('after-review')
 more('shuffle');more('restoreQuizOrder')
 check(String(quiz.keys)===String(keys)&&!mixNote(row()),'reordered confirmation')
 return 'OK'
}catch(e){return e.message+' @ '+e.line}finally{request=sender}
