// Run with --pickers in the isolated QA app and an already recognized math fixture.
const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms))
const check=(value,reason)=>{if(!value)throw Error(reason)}
const query=s=>document.querySelector(s)
const hit=s=>{const b=query(s);check(b&&!b.disabled,s);b.click()}
const trigger=id=>'.pick-button[data-select="'+id+'"]'
const key=(id,key)=>query(trigger(id)).dispatchEvent(new KeyboardEvent('keydown',{key,cancelable:true,bubbles:true}))
const shot=async name=>{await wait(350);desktopSend('snapshot',{name});await wait(260)}
const choose=(id,n)=>{
 const menu=query('.pick-menu')
 check(menu && query(trigger(id)).getAttribute('aria-controls')===menu.id,'missing list')
 const b=menu.getBoundingClientRect()
 check(b.width>0&&b.height>0&&b.top>=0&&b.bottom<=innerHeight&&b.right<=innerWidth,'menu overflow')
 menu.children[n].click()
 check(!query('.pick-menu'),'still open')
}
try{
 desktopCommand('settings')
 check(query('#days').hidden&&query('#space').hidden,'native selects visible')
 await shot('settings')
 hit(trigger('days'))
 check(query('.pick-menu [aria-selected=true]')?.textContent.includes('天后再练'),'selected label')
 await shot('days')
 const oldDays=data.days
 key('days','End');key('days','Escape')
 check(data.days===oldDays&&!query('.pick-menu'),'escape should cancel')
 hit(trigger('days'));key('days','End');key('days','Enter')
 check(data.days===7&&query('#days').value==='7','days change')
 hit(trigger('space'));choose('space',0)
 await flush()
 const saved=(await request('library')).data
 check(saved.space===0&&saved.days===7,'settings not saved')
 desktopCommand('quiz')
 check(quiz.space===0,'quiz did not inherit defaults')
 const sidebar=query('.quiz-sidebar'),paper=query('.quiz-paper'),before=paper.scrollTop
 sidebar.scrollTop=sidebar.scrollHeight
 await wait(160)
 const top=sidebar.scrollTop
 hit('[data-do="quizSettings"]')
 const bounds=query(trigger('space')).getBoundingClientRect()
 const modal=query('.dialog').getBoundingClientRect()
 check(bounds.top>=modal.top&&bounds.bottom<=modal.bottom&&paper.scrollTop===before&&sidebar.scrollTop===top,'quiz settings scroll')
 hit(trigger('space'));choose('space',1)
 hit('.dialog [data-do="close"]')
 check(quiz.space===0&&data.space===0&&paper.scrollTop===before&&sidebar.scrollTop===top,'quiz settings cancel')
 hit('[data-do="quizSettings"]')
 hit(trigger('space'));choose('space',2)
 hit('[data-do="applyQuizSettings"]')
 check(quiz.space===120&&data.space===0,'quiz space')
 desktopCommand('book')
 hit(trigger('topic'))
 await shot('topic')
 choose('topic',1)
 check(topic!=='全部'&&query('#topic').value===topic&&query('.entry'),'topic filter')
 const long='小数四则混合运算 · 带括号的多步计算与应用题'
 const select=query('#topic')
 for(let n=0;n<20;n++)select.add(new Option(long+n,'t'+n))
 hit(trigger('topic'));key('topic','End')
 check(query('.pick-menu').scrollTop>0,'reveal active item')
 key('topic','Escape')
 desktopCommand('papers')
 if(query('.exam-card'))hit('.paper-output .more-trigger')
 hit('[data-do^="pdf:"]')
 if(query('[data-do=editMapping]'))hit('[data-do=editMapping]')
 if(!query('#pdfPart')){
  check(query('#uploadPDF'),'source file input')
  const doc=pdfSession
  doc.info={count:1,pages:[{width:595,height:842,thumb:fileURL(doc.p,'preview.jpg')}]}
  doc.file={name:'合成试卷.pdf'}
  doc.rotation=0
  doc.layout='full'
  initMapping(doc)
  showMapping(doc)
 }
 await wait(250)
 const half=query('#pdfPart')?'pdfPart':'pairHalf0'
 hit(trigger(half))
 await shot('pdf')
 key(half,'ArrowDown');key(half,'Escape')
 check(query('.dialog')&&!query('.pick-menu')&&query('#'+half).value==='full','PDF dialog Escape')
 hit(trigger(half));choose(half,1)
 check(query('#'+half).value==='left','PDF selection')
 hit(trigger(half));key(half,'Tab')
 check(query('.dialog')&&!query('.pick-menu'),'tab close')
 hit('[data-do="close"]')
 desktopCommand('settings')
 const days=query(trigger('days'))
 days.style.cssText='position:fixed;bottom:12px;right:12px'
 days.click()
 check(query('.pick-menu').classList.contains('pick-above'),'should open upward')
 check(query('.pick-menu').getBoundingClientRect().bottom<=days.getBoundingClientRect().top,'upward overlap')
 document.body.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true}))
 check(!query('.pick-menu'),'outside click')
 return 'OK'
}catch(e){return 'Picker failure: '+String(e.message).slice(0,100)}
