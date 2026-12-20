// Render the actual sidebar in an isolated viewport without changing the Mac window.
const check=(v,msg)=>{if(!v)throw Error(msg)}
const frame=document.createElement('iframe')
frame.style='position:fixed;left:0;top:0;height:810px;background:#fff'
try{
 document.body.append(frame)
 const doc=frame.contentDocument
 doc.head.append(document.querySelector('style').cloneNode(true))
 doc.body.innerHTML='<div id="app">'+$('#rail').outerHTML+'<div id="wrap"></div></div>'
 const button=doc.querySelector('.device')
 const status=button.querySelector('[data-scanner-status]'),dot=button.querySelector('i')
 button.querySelector('b').textContent='EPSON L4260 Series'
 status.textContent='局域网 · 连接成功'
 const colors=['available','pending','connected','error','idle'].map(s=>{
   dot.dataset.state=s
   return frame.contentWindow.getComputedStyle(dot).backgroundColor
 })
 check(new Set(colors).size===5,'not five colors')
 for(const w of [820,1024,1120,1121,1240,1440]){
  frame.style.width=w+'px'
  for(const compact of [false,true]){
   doc.querySelector('#app').classList.toggle('compact',compact)
   await new Promise(r=>setTimeout(r,300))
   const mini=doc.querySelector('#rail').clientWidth<120
   const dr=dot.getBoundingClientRect(),br=button.getBoundingClientRect(),sr=status.getBoundingClientRect()
   const tag=' '+w+' compact='+compact
   check(dr.width>0&&dr.height>0&&dr.left>br.left&&dr.right<br.right&&dr.top>br.top&&dr.bottom<br.bottom,'invisible dot'+tag)
   if(!mini){
    check(sr.right<button.lastElementChild.getBoundingClientRect().left,'arrow overlap'+tag)
    check(sr.width>0&&sr.right<br.right&&Math.abs(sr.top+sr.height/2-dr.top-dr.height/2)<3,'bad alignment'+tag)
    check(button.scrollWidth<=button.clientWidth+1,'overflow'+tag)
   }
  }
 }
 return 'OK'
}catch(e){return 'layout: '+e.message}
finally{frame.remove()}
