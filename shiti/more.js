// Keep each action in its owning card or dialog so existing selectors,
// pressed states and the document's data-do handlers keep working.
let moreSequence=0
function moreActions(html,label='更多操作'){
 if(!html.trim())return ''
 const id='more-actions-'+(++moreSequence)
 return `<div class="more-actions">
  <button type="button" class="btn more-trigger" aria-expanded="false" aria-controls="${id}">
   <svg width="18" height="18" viewBox="0 0 18 18" fill="currentColor" aria-hidden="true">
    <circle cx="3" cy="9" r="1.5"/><circle cx="9" cy="9" r="1.5"/><circle cx="15" cy="9" r="1.5"/>
   </svg>${esc(label)}
  </button>
  <div id="${id}" class="more-list" role="group" aria-label="${esc(label)}" popover="manual" hidden>${html}</div>
 </div>`
}

;(()=>{
 let active=null
 function close(restore=false){
  if(!active)return
  const {trigger,list,events,observer}=active
  active=null
  events.abort()
  observer.disconnect()
  if(list.hidePopover&&list.matches(':popover-open'))list.hidePopover()
  list.hidden=true
  trigger.setAttribute('aria-expanded','false')
  if(restore&&trigger.isConnected)trigger.focus({preventScroll:true})
 }
 function open(trigger){
  close()
  pickers.close()
  const list=trigger.nextElementSibling
  trigger.focus({preventScroll:true})
  trigger.setAttribute('aria-expanded','true')
  list.hidden=false
  list.style.maxHeight=''
  syncMatchMenu(list)
  // The WebKit top layer escapes scroll clipping without moving the buttons.
  list.showPopover?.()
  const rect=trigger.getBoundingClientRect(),edge=10,gap=6
  const above=rect.top-gap-edge,below=innerHeight-rect.bottom-gap-edge
  const up=below<list.offsetHeight&&above>below
  list.style.maxHeight=Math.min(440,up?above:below)+'px'
  list.style.left=Math.max(edge,Math.min(rect.right,innerWidth-edge)-list.offsetWidth)+'px'
  list.style.top=up?'auto':rect.bottom+gap+'px'
  list.style.bottom=up?innerHeight-rect.top+gap+'px':'auto'
  list.classList.toggle('more-above',up)
  list.scrollTop=0

  const events=new AbortController(),opts={capture:true,signal:events.signal}
  const observer=new MutationObserver(()=>{
   if(!trigger.isConnected||trigger.closest('.dialog')!==document.querySelector('.dialog'))close()
  })
  active={trigger,list,events,observer}
  observer.observe(document.body,{childList:true,subtree:true})
  const outside=e=>{if(!trigger.parentElement?.contains(e.target))close()}
  document.addEventListener('pointerdown',outside,opts)
  document.addEventListener('focusin',outside,opts)
  document.addEventListener('scroll',e=>{if(!list.contains(e.target))close()},opts)
  window.addEventListener('blur',()=>close(),{signal:events.signal})
  window.addEventListener('resize',()=>close(),opts)
 }
 document.addEventListener('click',e=>{
  const trigger=e.target.closest('.more-trigger')
  if(trigger){
   e.stopPropagation()
   if(active?.trigger===trigger)close(true)
   else if(!busy)open(trigger)
  }else if(active){
   if(!active.list.contains(e.target))close()
   else if(e.target.closest('button:not(:disabled)'))close(true)
  }
 },true)
 // Handle Escape before the application's dialog listener. Tab leaves the
 // disclosure in the normal tab order, including in a modal footer.
 document.addEventListener('keydown',e=>{
  if(active&&(e.key==='Escape'||e.key==='Tab')){
   close(true)
   if(e.key==='Escape'){e.preventDefault();e.stopPropagation()}
   return
  }
  if(e.metaKey||e.ctrlKey||e.altKey||e.isComposing||busy)return
  if(!['ArrowDown','ArrowUp','Home','End'].includes(e.key))return
  const trigger=e.target.closest('.more-trigger')
  if(!trigger&&!active?.list.contains(e.target))return
  e.preventDefault()
  if(!active)open(trigger)
  const items=Array.from(active.list.querySelectorAll('button:not(:disabled)')).filter(b=>b.getClientRects().length)
  if(!items.length)return
  const i=items.indexOf(document.activeElement)
  const index=e.key==='Home'?0:e.key==='End'?items.length-1:
    e.key==='ArrowDown'?(i+1)%items.length:(i<=0?items.length:i)-1
  items[index].focus({preventScroll:true})
  items[index].scrollIntoView({block:'nearest'})
 },true)
 moreActions.close=close
})()
