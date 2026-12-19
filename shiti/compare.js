// A second viewport for the same editor coordinates. The scan owns all edits.
;(()=>{
  const source=hasTeacher?'原版试卷':'AI 重排卷'
  const sheet=hasTeacher?'teacherSheet':'blankSheet'
  scrollBox.insertAdjacentHTML('beforebegin',`
    <div class="compare-label"><strong>批改卷</strong><span>在此调整选框</span></div>
    <div class="compare-label reference"><strong>${source}</strong><span>同步对照</span></div>`)
  scrollBox.insertAdjacentHTML('afterend',`
    <div id="comparePane" role="region" aria-label="${source}同步对照" tabindex="0" hidden>
      <div id="compareDesk"><div id="comparePaper">
        <svg id="compareArt" viewBox="0 0 ${W} ${H}" aria-label="${source}"><use href="#${sheet}"/></svg>
        <svg id="compareLayer" viewBox="0 0 ${W} ${H}" aria-hidden="true"></svg>
      </div></div>
    </div>`)
  const pane=$('#comparePane'), reference=$('#comparePaper'), overlay=$('#compareLayer')
  if(session.checkAlignment){
    const inspect=document.createElement('button')
    inspect.textContent='核对原版位置'
    inspect.onclick=()=>parent.addCurrentPDF()
    $('.compare-label.reference span').replaceWith(inspect)
  }
  const listButton=$('#mobileList'), wide=matchMedia('(min-width:901px)')
  const toolbar=$('.toolbar'), scale=$('#scale')
  let oldZoom=null
  // Scroll events are asynchronous. Ignore echoes, including the occasional
  // one-pixel difference between the two panes at an odd viewport width.
  const echoed=new WeakMap()
  function mirrorScroll(from,to){
    if(pane.hidden)return
    if(from.scrollLeft!==to.scrollLeft)to.scrollLeft=from.scrollLeft
    if(from.scrollTop!==to.scrollTop)to.scrollTop=from.scrollTop
    echoed.set(to,[to.scrollLeft,to.scrollTop])
  }
  for(const [from,to] of [[scrollBox,pane],[pane,scrollBox]]){
    from.addEventListener('scroll',()=>{
      const last=echoed.get(from)
      echoed.delete(from)
      if(last&&last[0]===from.scrollLeft&&last[1]===from.scrollTop)return
      mirrorScroll(from,to)
    })
  }
  pane.addEventListener('wheel',e=>{
    if(!e.ctrlKey&&!e.metaKey)return
    e.preventDefault()
    const offset=pane.getBoundingClientRect().left-scrollBox.getBoundingClientRect().left
    if(!gesture)setZoom(zoom*Math.exp(-e.deltaY*.006),e.clientX-offset,e.clientY)
  },{passive:false})

  function syncSize(){
    reference.style.width=paper.style.width
    reference.style.height=paper.style.height
    mirrorScroll(scrollBox,pane)
  }
  function syncSelection(){
    // Mirror the active outline, badge, and live freehand path, without
    // duplicating SVG ids or presenting draggable handles on the reference.
    const clone=layer.cloneNode(true)
    clone.querySelectorAll('[data-handle]').forEach(el=>el.remove())
    clone.querySelectorAll('[id]').forEach(el=>el.removeAttribute('id'))
    overlay.replaceChildren(...clone.children)
  }
  const dimensions=new MutationObserver(syncSize)
  const selections=new MutationObserver(syncSelection)
  overlay.addEventListener('click',e=>{
    const box=e.target.closest('[data-key]')
    if(box&&!gesture)choose(Number(box.dataset.key))
  })

  function reflectList(){
    const expanded=!document.body.classList.contains('hide-cards')
    if(!pane.hidden&&wide.matches){
      listButton.setAttribute('aria-expanded',String(expanded))
      listButton.title=expanded?'收起错题清单':'展开错题清单'
      listButton.setAttribute('aria-label',listButton.title)
    }else{
      listButton.removeAttribute('aria-expanded')
      listButton.removeAttribute('title')
      listButton.removeAttribute('aria-label')
    }
  }
  wide.addEventListener('change',reflectList)
  listButton.addEventListener('click',e=>{
    if(pane.hidden||!wide.matches)return
    e.stopImmediatePropagation()
    document.body.classList.toggle('hide-cards')
    reflectList()
    requestAnimationFrame(()=>{if(selected())reveal(selected())})
  },true)

  window.choosePracticeSource=teacher=>{
    if(teacher&&!hasTeacher)return
    useTeacher=!!teacher
    parent.paperSource(useTeacher)
    paintView(blank)
  }
  // Keep the editing tools and list toggle together in both desk layouts.
  listButton.before(toolbar)
  scale.onclick=()=>setZoom(hasTeacher&&!pane.hidden&&!fit?null:1)
  function zoomHint(){
    scale.title=hasTeacher&&!pane.hidden&&!fit?'适应宽度':'查看原始大小 (100%)'
  }
  new MutationObserver(zoomHint).observe(scale,{childList:true})
  window.setComparison=enabled=>{
    const on=!!enabled
    if(on===(!pane.hidden))return
    if(gesture)cancelGesture()
    if(on)oldZoom=fit?null:zoom
    pane.hidden=!on
    document.body.classList.toggle('comparing',on)
    document.body.classList.toggle('paired-review',hasTeacher&&on)
    document.body.classList.remove('hide-cards')
    $('aside').classList.remove('open')
    reflectList()
    paintView(false)
    setZoom(on?null:oldZoom)
    if(selected())reveal(selected())
    if(on){
      syncSize()
      syncSelection()
      dimensions.observe(paper,{attributes:true,attributeFilter:['style']})
      selections.observe(layer,{childList:true,subtree:true})
    }else{
      dimensions.disconnect()
      selections.disconnect()
      overlay.replaceChildren()
    }
    parent.setComparing?.(on)
  }
  if(session.compare)window.setComparison(true)
})()
