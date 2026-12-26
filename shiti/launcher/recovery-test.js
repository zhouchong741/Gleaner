// SHITI_QA. Synthetic image and empty notes only. Never invoke scanner or AI.
const check=(ok,msg)=>{if(!ok)throw Error(msg)}
const wait=ms=>new Promise(r=>setTimeout(r,ms))
const until=async (f,msg)=>{for(let n=0;n<200;n++){if(f())return;await wait(50)}throw Error(msg)}
const click=sel=>{const el=$(sel);check(el&&!el.disabled,sel);el.click()}
try{
 if(recoveryMode){
  check($('#view').textContent.includes('恢复本机资料'),'no recovery screen')
  click('[data-do="localHistory"]')
  await until(()=>$('.backup-version'),'history')
  click('.backup-version')
  check($('[data-do^="restoreIndex:"]'),'no confirmation')
  closeDialog()
  return 'OK'
 }
 check(unfinishedScans.length===1&&catalog.length===1,'missing inbox')
 const id=unfinishedScans[0].id
 click('[data-do="scanInbox"]')
 click('[data-do^="discardScan:"]')
 await until(()=>!busy&&!$('.scan-notice'),'discard')
 desktopCommand('papers')
 click('[data-do="scanInbox:trash"]')
 click('[data-do^="returnScan:"]')
 await until(()=>!busy&&$('[data-do^="scanPreview:"]'),'return')
 click('[data-do^="scanPreview:"]')
 await until(()=>$('.scan-recovery-preview')?.naturalWidth>0,'preview')
 check($('#recoverGroup').value===catalog[0].group&&$('#confirmScan').disabled,'default and duplicate')
 check($('.scan-recovery-preview').getBoundingClientRect().bottom<innerHeight,'preview clipping')
 click('#keepDuplicate')
 click('#confirmScan')
 await until(()=>!busy&&route==='scan'&&scanPage?.id===id,'recover')
 check(!unfinishedScans.length&&catalog.length===2&&scanPage.part===2,'part')
 check(!$('[data-do="recognize"]')&&$('[data-do^="confirmPage:"]').disabled&&$('[data-do="adjust"]'),'manual review')
 click('.scan-layout .primary[data-do^="confirmExam:"]')
 await until(()=>$('.crop-surface img')?.naturalWidth>0,'crop loaded')
 closeDialog()
 return 'OK'
}catch(e){return e.message}
