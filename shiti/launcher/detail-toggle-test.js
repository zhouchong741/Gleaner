// SHITI_QA only, on the private five-page copy. Never write to the archive.
const guard=(ok,why)=>{if(!ok)throw Error(why)}
const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms))
const revision=rev
try{
 const box=checked().find(b=>b.id==='5-1'&&b.kind==='manual'&&pageFor(b)?.part===4)
 guard(box&&pageFor(box).teacher&&!dirty,'missing manual sample')
 detail(box.key)
 const dialog=$('.dialog'),body=dialog.querySelector('.modbody')
 const answer=dialog.querySelector('details.answer'),note=$('#note')
 const frame=dialog.querySelector('.detail-question')
 const layers=Array.from(frame.querySelectorAll(':scope > svg'))
 const tab=mode=>$('.dialog [data-do="detailView:'+mode+'"]')
 answer.open=true
 // Simulate a note in progress without dispatching input or triggering a save.
 note.value='保留编辑状态'
 body.style.maxHeight='320px'
 body.scrollTop=55
 // Wait for the first pop to finish even when WebKit delays its first frame.
 const settled=()=>getComputedStyle(dialog).opacity==='1'&&!dialog.getAnimations().some(a=>a.playState==='running')
 for(let i=0;i<100&&!settled();i++)await pause(20)
 guard(settled(),'initial animation did not finish')
 const top=body.scrollTop,rect=frame.getBoundingClientRect()
 guard(top>0&&rect.height>0,'expected a scrolled detail')
 for(let i=0;i<60;i++){
  const blank=i%2===0
  const button=tab(blank?'空白题':'批改卷')
  button.focus({preventScroll:true})
  button.click()
  if(i%4===0)await pause(25)
  guard(dialog===$('.dialog')&&dialog.isConnected,'dialog replaced')
  guard(answer.open&&note===$('#note')&&note.value==='保留编辑状态','lost note or answer')
  guard(document.activeElement===button&&button.getAttribute('aria-pressed')==='true','lost focus or selection')
  guard(top===body.scrollTop&&rect.height===frame.getBoundingClientRect().height,'layout shifted')
  guard(settled(),'replayed animation')
  guard(layers.length===2&&layers.every(n=>n.isConnected),'remounted crop')
  const visible=layers.filter(n=>getComputedStyle(n).visibility==='visible')
  const expected=(blank?'#teacherSheet':'#markedSheet')+box.pid
  guard(visible.length===1&&visible[0].querySelector('use').getAttribute('href')===expected,'wrong layer')
 }
 closeDialog()
 guard(!dirty&&rev===revision,'archive changed')
 return 'OK'
}catch(e){return 'Detail toggle '+String(e.message).slice(0,80)+' '+Number(e.line||0)}
