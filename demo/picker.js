// Shared by the Mac app and the standalone demo. The underlying select remains
// the source of truth for form values, filtering and existing change handlers.
const pickers=(()=>{
 let active=null
 function close(){
  if(!active)return
  const {button,menu,events}=active
  events.abort()
  menu.remove()
  button.setAttribute('aria-expanded','false')
  button.removeAttribute('aria-activedescendant')
  button.removeAttribute('aria-controls')
  active=null
 }
 function open(select,button){
  close()
  const options=Array.from(select.options)
  if(select.disabled||!options.length)return
  const menu=document.createElement('div')
  menu.className='pick-menu'
  menu.id=select.id+'-list'
  menu.setAttribute('role','listbox')
  menu.setAttribute('aria-label',select.getAttribute('aria-label'))
  const events=new AbortController()
  const {signal}=events
  active={button,menu,events}
  const rows=options.map((opt,i)=>{
   const row=document.createElement('div')
   row.id=menu.id+'-'+i
   row.setAttribute('role','option')
   row.setAttribute('aria-selected',String(opt.selected))
   if(opt.disabled)row.setAttribute('aria-disabled','true')
   row.textContent=opt.label
   if(opt.selected)row.insertAdjacentHTML('beforeend',icon('tick',16))
   row.addEventListener('pointermove',e=>{if(e.pointerType!=='touch')highlight(i,false)})
   row.addEventListener('click',()=>choose(i))
   menu.append(row)
   return row
  })
  button.focus({preventScroll:true})
  button.setAttribute('aria-expanded','true')
  button.setAttribute('aria-controls',menu.id)
  // Mount outside scrollable cards. In a modal, the top layer keeps the
  // list inside the dialog's accessibility tree without clipping its edges.
  const dialog=button.closest('.dialog')
  if(dialog&&typeof menu.showPopover==='function'){
   menu.popover='manual'
   dialog.append(menu)
   menu.showPopover()
  }else document.body.append(menu)

  const bounds=button.getBoundingClientRect(),edge=10,gap=6
  const width=Math.min(innerWidth-2*edge,Math.max(bounds.width,Math.min(300,menu.scrollWidth+4)))
  menu.style.width=width+'px'
  const below=innerHeight-bounds.bottom-gap-edge,above=bounds.top-gap-edge
  const up=below<Math.min(282,menu.scrollHeight+2)&&above>below
  menu.style.maxHeight=Math.min(282,up?above:below)+'px'
  menu.style.left=Math.max(edge,Math.min(bounds.left,innerWidth-width-edge))+'px'
  menu.style[up?'bottom':'top']=(up?innerHeight-bounds.top+gap:bounds.bottom+gap)+'px'
  menu.classList.toggle('pick-above',up)

  let index=-1
  function highlight(i,reveal=true){
   if(!options[i]||options[i].disabled)return
   rows[index]?.classList.remove('pointed')
   index=i
   const row=rows[i]
   row.classList.add('pointed')
   button.setAttribute('aria-activedescendant',row.id)
   if(!reveal)return
   const top=row.offsetTop-5,bottom=row.offsetTop+row.offsetHeight+5
   if(top<menu.scrollTop)menu.scrollTop=top
   else if(bottom>menu.scrollTop+menu.clientHeight)menu.scrollTop=bottom-menu.clientHeight
  }
  function choose(i){
   if(!options[i]||options[i].disabled||select.disabled)return
   close()
   button.focus({preventScroll:true})
   if(select.selectedIndex===i)return
   select.selectedIndex=i
   select.dispatchEvent(new Event('input',{bubbles:true}))
   select.dispatchEvent(new Event('change',{bubbles:true}))
  }
  highlight(select.selectedIndex)
  if(index<0)highlight(options.findIndex(o=>!o.disabled))
  function move(start,step){
   for(let i=start;options[i];i+=step){
    if(!options[i].disabled){highlight(i);return}
   }
  }
  let prefix='',lastKey=0
  button.addEventListener('keydown',e=>{
   if(e.key==='Tab'){close();return}
   if(e.metaKey||e.ctrlKey||e.isComposing)return
   switch(e.key){
    case 'ArrowDown':move(index+1,1);break
    case 'ArrowUp':move(index-1,-1);break
    case 'Home':move(0,1);break
    case 'End':move(options.length-1,-1);break
    case ' ':case 'Enter':choose(index);break
    case 'Escape':close();break
    default:{
     if(e.key.length!==1)return
     const now=performance.now()
     prefix=(now-lastKey<750?prefix:'')+e.key.toLocaleLowerCase()
     lastKey=now
     highlight(options.findIndex(o=>!o.disabled&&o.label.toLocaleLowerCase().startsWith(prefix)))
    }
   }
   e.preventDefault()
   e.stopPropagation()
  },{signal})
  menu.addEventListener('mousedown',e=>e.preventDefault(),{signal})
  const outside=e=>{if(!button.contains(e.target)&&!menu.contains(e.target))close()}
  document.addEventListener('pointerdown',outside,{capture:true,signal})
  document.addEventListener('focusin',outside,{capture:true,signal})
  document.addEventListener('scroll',e=>{if(!menu.contains(e.target))close()},{capture:true,signal})
  window.addEventListener('blur',close,{signal})
  window.addEventListener('resize',close,{signal})
 }
 function mount(root){
  close()
  for(const select of root.querySelectorAll('select:not([multiple]):not([hidden])')){
   const button=document.createElement('button')
   button.type='button'
   button.className='pick-button'
   button.dataset.select=select.id
   button.setAttribute('role','combobox')
   button.setAttribute('aria-haspopup','listbox')
   button.setAttribute('aria-expanded','false')
   button.innerHTML='<span></span>'+icon('down',16)
   function sync(){
    const text=select.selectedOptions[0]?.label||''
    button.firstElementChild.textContent=text
    button.setAttribute('aria-label',select.getAttribute('aria-label')+'，'+text)
    button.title=text
    button.disabled=select.disabled
   }
   select.addEventListener('change',sync)
   button.addEventListener('click',()=>{
    if(active?.button===button)close()
    else open(select,button)
   })
   button.addEventListener('keydown',e=>{
    if(!active&&['ArrowDown','ArrowUp','Home','End'].includes(e.key)){
     e.preventDefault()
     open(select,button)
    }
   })
   sync()
   select.hidden=true
   select.after(button)
  }
 }
 return {mount,close}
})()
