// SHITI_QA_SCRIPT with check.zsh's empty library. All exam data stays in memory.
const check=(ok,msg)=>{if(!ok)throw Error(msg)}
const pause=ms=>new Promise(done=>setTimeout(done,ms))
const shot=async name=>{await pause(300);desktopSend('snapshot',{name});await pause(300)}
const topics=['求相差数','比较大小','七巧板图形','乘法与估算','减法的应用','人民币认识','统计表整理','人民币付款','购物减法应用']
const rows=()=>$$('#view .legend button[data-do^="topic:"]')
const checkWidth=()=>{
 for(const el of $$('#view, #view .content, #view .twocol, #view .twocol .panel, #view .dist, #view .legend'))
  check(el.scrollWidth<=el.clientWidth+1,route+' horizontal overflow '+el.className)
}
const initial=catalog,previous=current,revision=rev,thumb=examThumb
const group='00000000000000000001'
try{
 check(!catalog.length&&!Object.keys(data.pages).length,'requires empty QA library')
 desktopCommand('chart')
 await shot('chart-empty')
 check(route==='chart'&&!rows().length&&!$('.knowledge'),'empty state')
 checkWidth()

 // Use the real two-page home card with a local SVG instead of fetching a scan.
 examThumb=p=>entire(p)
 catalog=[topics.slice(0,6),topics.slice(6).concat(topics.slice(0,2))].map((names,i)=>{
  const id=i?group+'2':group
  const questions=names.map((topic,j)=>({pid:id,id:'q'+j,topic,title:'第 '+(j+1)+' 题',x:0,y:j*195,w:900,h:150}))
  data.pages[id]={boxes:questions.map((q,j)=>({...q,key:j+1,ok:true})),draft:null}
  $('#art').insertAdjacentHTML('beforeend',`<g id="markedSheet${id}">${questions.map(q=>
   `<text x="30" y="${q.y+85}" font-size="36">${q.title}　${q.topic}</text>`).join('')}</g>`)
  return {id,group,part:i+1,title:'数学单元练习',date:'2026-12-19',subject:'数学',size:'A4',height:1272,questions}
 })
 current=catalog[0]
 desktopCommand('home')
 await shot('chart-home')
 check(route==='home'&&rows().length,'home legend')
 check(rows().length===4&&$('.legend [data-do="go:chart"] b').textContent==='5 道','home remainder')
 checkWidth()
 $('.legend [data-do="go:chart"]').click()
 await shot('chart')
 checkWidth()
 check(rows().length===9&&data.boxes.length===11,'distribution totals')
 const legend=$('#view .legend'),bounds=legend.getBoundingClientRect()
 const [left,right]=$$('.topic-panels .panel')
 check(left.clientHeight===right.clientHeight&&right.clientHeight<540,'uneven or tall analysis panels')
 check(new Set($$('.ring [data-point]').map(el=>el.getAttribute('stroke'))).size===9,'repeated segment colors')
 check(legend.scrollHeight<=legend.clientHeight+1,'legend requires scrolling')
 const entry=name=>rows().find(el=>el.dataset.do==='topic:'+encodeURIComponent(name))
 topics.forEach((name,i)=>{
  const el=entry(name),r=el?.getBoundingClientRect()
  check(r?.height>0&&r.top>=bounds.top-1&&r.bottom<=bounds.bottom+1,'clipped '+name)
  check(el.textContent.includes(name)&&el.textContent.includes(i<2?'2 道':'1 道'),'label or count '+name)
  check($$('.knowledge')[i].dataset.do===el.dataset.do,'different order '+name)
 })
 entry(topics[4]).dispatchEvent(new PointerEvent('pointerover',{bubbles:true}))
 check($$('.topic-panels .highlight[data-point="4"]').length===3,'linked highlight')
 await shot('chart-hover')
 const grid=$('.topic-panels')
 grid.style.width='865px'
 checkWidth()
 check(legend.scrollHeight<=legend.clientHeight+1,'compact legend')
 grid.style.width=''
 // Check horizontal and vertical scrollbars separately, including nested scrollers.
 const outer=document.createElement('div')
 outer.style.cssText='position:fixed;top:110px;left:320px;z-index:20;background:#fff;width:290px;height:230px;overflow:auto'
 outer.innerHTML='<div style="height:600px;padding:100px 20px"><div style="overflow:auto"><div style="width:600px;height:70px;background:#f6f7fb"></div></div></div>'
 document.body.append(outer)
 const inner=outer.firstElementChild.firstElementChild
 const width=outer.clientWidth,height=inner.clientHeight
 outer.scrollTop=40
 await pause(100)
 check(outer.hasAttribute('data-scrolling')&&!inner.hasAttribute('data-scrolling'),'isolated vertical scroll')
 inner.scrollLeft=100
 // Snapshot I/O can outlast the 850 ms scroll indicator. Observe it first.
 for(let n=0;n<50&&!inner.hasAttribute('data-scrolling');n++)await pause(20)
 check(inner.hasAttribute('data-scrolling')&&inner.scrollLeft===100,'horizontal scroll')
 desktopSend('snapshot',{name:'scroll-active'})
 await pause(1050)
 check(!outer.querySelector('[data-scrolling]')&&!outer.hasAttribute('data-scrolling'),'idle scrollbars')
 check(outer.clientWidth===width&&inner.clientHeight===height,'scrollbar layout shift')
 await shot('scroll-idle')
 outer.remove()
 entry(topics[0]).click()
 check(route==='book'&&$$('#books .entry').length===2&&bookSelection().every(b=>meta(b).topic===topics[0]),'topic filter')
 desktopCommand('chart')
 $('.ring circle[data-point="4"]').dispatchEvent(new MouseEvent('click',{bubbles:true}))
 check(route==='book'&&bookSelection().length===1&&meta(bookSelection()[0]).topic===topics[4],'ring filter')
 const first=catalog[0]
 catalog=[first]
 const boxes=state(first).boxes
 state(first).boxes=boxes.slice(0,1)
 desktopCommand('chart')
 check(rows().length===1&&$('.ring b').textContent==='1','single topic')
 checkWidth()
 for(let j=1;j<17;j++){
  const q={...first.questions[0],topic:'较长的知识点名称及计算题型 '+j,id:'long'+j}
  first.questions.push(q)
  state(first).boxes.push({...q,ok:true,key:j+1})
 }
 catalog=catalog.slice() // Synthetic page data was edited outside the normal reload path.
 desktopCommand('chart')
 check(rows().length===17&&$$('.knowledge').length===17,'long topic list')
 checkWidth()
 check($('.legend').clientHeight>0&&$('.legend').scrollHeight<=$('.legend').clientHeight+1,'nested long legend')
 check(rev===revision&&!dirty,'chart changed archive')
 return 'OK'
}catch(e){return 'Chart check '+String(e.message).slice(0,110)+' '+String(e.line||'')}
finally{
 if(catalog!==initial){
  for(const id of [group,group+'2']){delete data.pages[id];$('#markedSheet'+id)?.remove()}
  catalog=initial;current=previous
 }
 examThumb=thumb
}
