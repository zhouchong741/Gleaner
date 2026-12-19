// Scroll doesn't bubble. Capture it in each document, including the proof editor.
;(()=>{
  const timers=new WeakMap()
  document.addEventListener('scroll',event=>{
    const el=event.target===document?document.scrollingElement:event.target
    if(!(el instanceof Element))return
    if(!timers.has(el))el.setAttribute('data-scrolling','')
    clearTimeout(timers.get(el))
    timers.set(el,setTimeout(()=>{
      el.removeAttribute('data-scrolling')
      timers.delete(el)
    },850))
  },{capture:true,passive:true})
})()
