const $=s=>document.querySelector(s), $$=s=>Array.from(document.querySelectorAll(s))
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const clone=o=>JSON.parse(JSON.stringify(o))
const paths={
 compare:'M3 4h18v16H3ZM12 4v16M6 9h3m-3 4h3m6-4h3m-3 4h3',
 upload:'M12 16V3M7 8l5-5 5 5M4 15v5h16v-5',
 trash:'M3 6h18M9 6V3h6v3M5 6l1 14q0 1 1 1h10q1 0 1-1l1-14M10 10v7m4-7v7',
 home:'M3 10 12 3l9 7v9q0 2-2 2H5q-2 0-2-2ZM9 16h6',
 scan:'M3 8V5q0-2 2-2h3m8 0h3q2 0 2 2v3M3 16v3q0 2 2 2h3m8 0h3q2 0 2-2v-3M2 12h20M8 8h8M8 16h5',
 spark:'M10 4C9 10 8 11 2 12.5c6 1.5 7 2.5 8 8.5 1.5-6 2.5-7 8-8.5C12.5 11 11.5 10 10 4ZM18.7 2v6m-3-3h6M19 17v4m-2-2h4',
 papers:'M3 6v13a2 2 0 0 0 2 2h12M7 3h9l5 5v9H7ZM16 3v5h5M11 12h6',
 book:'M4 5q0-2 2-2h13a1 1 0 0 1 1 1v13H6a2 2 0 0 0 0 4h14M4 5v14M8 3v14M12 8h4m-4 4h3',
 pencil:'M15 5l4 4M4 20l4-1L21 6a2 2 0 0 0 0-3 2 2 0 0 0-3 0L5 16z',
 quiz:'M20 11v8q0 2-2 2H5q-2 0-2-2V6q0-2 2-2h8M9 15l1-4 9-9 3 3-9 9zM16.5 4.5l3 3',
 date:'M5 5h14q2 0 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7q0-2 2-2ZM7 3v4m10-4v4M3 10h18M9 15l2 2 4-4',
 chart:'M3 20h18M6 16v-5m6 5V4m6 12V8',
 settings:'M9 4l.7-2h4.6l.7 2 2 1.3 2.3-.3 2.3 4-1.7 1.6v2.8l1.7 1.6-2.3 4-2.3-.3-2 1.3-.7 2H9.7L9 20l-2-1.3-2.3.3-2.3-4 1.7-1.6v-2.8L2.4 9l2.3-4 2.3.3zM15.4 12a3.4 3.4 0 1 1-6.8 0 3.4 3.4 0 1 1 6.8 0',
 help:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M9 9a3 3 0 1 1 4 2.83Q12 12.3 12 14M12 17h.01',
 printer:'M6 8V3h12v5M6 17H3a1 1 0 0 1-1-1v-6q0-2 2-2h16q2 0 2 2v6a1 1 0 0 1-1 1h-3M6 14h12v7H6zM17 11h1',
 menu:'M4 4h16q1 0 1 2v12q0 2-1 2H4q-1 0-1-2V6q0-2 1-2ZM9 4v16',
 next:'M9 5l7 7-7 7',down:'M6 9l6 6 6-6',back:'M15 5l-7 7 7 7',right:'M4 12h16m-6-6 6 6-6 6',
 clock:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M12 6v6l4 2',
 good:'M21.5 12a9.5 9.5 0 1 1-19 0 9.5 9.5 0 1 1 19 0M8 12l3 3 5-6',
 award:'M19 9a7 7 0 1 1-14 0 7 7 0 1 1 14 0M8 15l-1 7 5-3 5 3-1-7M10 9l1.6 1.6L15 7',
 file:'M5 3h9l5 5v13H5ZM14 3v5h5M9 12h6m-6 4h4',
 star:'M12 2l3.1 6.4 7 1-5.05 4.9L18.2 21 12 17.8 5.8 21l1.15-6.7-5.05-4.9 7-1Z',
 eye:'M2 12Q12-3 22 12 12 27 2 12ZM15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0',
 search:'M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0M16 16l5 5',
 close:'M6 6l12 12M6 18 18 6',tick:'M4 12l5 5L20 6',plus:'M5 12h14M12 5v14',
 shuffle:'M3 6h2c7 0 7 12 14 12h2m-3-3 3 3-3 3M3 18h2q3 0 5-4m4-5q2-3 5-3h2m-3-3 3 3-3 3',
 reset:'M3 4v6h6 M3 10a9 9 0 1 1 1 7',
 play:'M7 4l12 8-12 8z',
 cap:'M2 9l10-5 10 5-10 5ZM6 11v6q6 5 12 0v-6m4-2v7',
 local:'M4 4h16q2 0 2 2v10H2V6q0-2 2-2M1 20h22',
 folder:'M2 6q0-2 2-2h5l2 3h9q2 0 2 2v9q0 2-2 2H4q-2 0-2-2zM3 10h18',
 key:'M10.5 10.5a6 6 0 1 1 3 3L10 17H7v3H3v-3.5ZM17 7h.01',
 info:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M12 16v-5m0-4h.01'
}
function icon(id,size=18){return `<svg class="icon" width="${size}" height="${size}" viewBox="0 0 24 24" aria-hidden="true"><path d="${paths[id]}"/></svg>`}
function btn(action,label,ic='',style='',extra=''){
 return `<button type="button" class="btn ${style}" data-do="${esc(action)}" ${extra}>${ic?icon(ic):''}${label}</button>`
}
const link=(act,label)=>btn(act,label+icon('next',14),'','link')
const tag=(s,kind='')=>`<span class="tag ${kind}">${s}</span>`
const pad=n=>String(n).padStart(2,'0')
const today=(d=new Date())=>`${d.getFullYear()}-${pad(d.getMonth()+1)}-${pad(d.getDate())}`
const dateLabel=d=>new Date(d+'T12:00:00').toLocaleDateString('zh-CN',{month:'long',day:'numeric'})

let route='home',focus=null,blank=false,timer,filter='全部',search='',topic='全部',clean=false,quiz=null,study=null,practiceFilter='待复习',dialogKey=null

const record=b=>data.notes[code(b)]||{}
const update=updateStudy
const mastery=b=>!!record(b).learned
const mastered=()=>reviewIndex().mastered
const due=()=>reviewIndex().due
const status=b=>!b.ok?'待确认':mastery(b)?'已掌握':record(b).date>today()?'已安排':'待复习'
const stateTag=b=>tag(status(b),!b.ok?'orange':mastery(b)?'green':'purple')
const sheetDefaults=()=>({title:'错题重练',space:data.space,answers:data.answers,showNumber:data.showNumber,name:data.name==='同学'?'':data.name,date:today()})
const cloneFrom=()=>({...sheetDefaults(),keys:checked().map(b=>b.key)})
function toast(msg){
 clearTimeout(timer);$('#toast').textContent=msg;$('#toast').classList.add('on')
 timer=setTimeout(()=>$('#toast').classList.remove('on'),2500)
}

const titles={home:'首页',scan:'扫描试卷',spark:'校对错题',papers:'试卷管理',book:'错题本',quiz:'智能组卷',date:'复习计划',chart:'学情分析',settings:'系统设置'}
const logo=`<svg viewBox="0 0 43 43" width="39" height="39" aria-hidden="true">
<defs><linearGradient id="brandGrad" x2="1" y2="1"><stop stop-color="#9688ff"/><stop offset="1" stop-color="#5a43de"/></linearGradient></defs>
<rect x="4" y="6" width="28" height="34" rx="7" fill="#c2b8ff" transform="rotate(-12 18 23)"/>
<rect x="9" y="3" width="30" height="35" rx="7.5" fill="url(#brandGrad)" transform="rotate(5 24 20)"/>
<path d="m16 19 5.1 5.6L31.5 14" fill="none" stroke="white" stroke-linecap="round" stroke-linejoin="round" stroke-width="3.8"/></svg>`
function syncProfileName(){
 const button=$('#rail .profile-settings')
 button.querySelector('.profile-name').textContent=data.name
 button.title=titles.settings+' · '+data.name
 button.setAttribute('aria-label',button.title)
}
function nav(){
 const item=id=>btn('go:'+id,`<span>${titles[id]}</span>`+(id==='spark'&&(pending().length||hasDraft())?`<em>${pending().length||'•'}</em>`:id==='book'&&data.boxes.length?`<em>${data.boxes.length}</em>`:''),id==='spark'?'pencil':id,'navbtn '+(route===id?'active':''),`title="${titles[id]}" ${route===id?'aria-current="page"':''}`)
 $('#rail').innerHTML=`<button class="brand" data-do="go:home">${logo}<b>拾题</b></button>
 <nav><small>工作台</small>${['home','scan','spark','papers'].map(item).join('')}
 <small>学习与复习</small>${['book','quiz','date','chart'].map(item).join('')}</nav>
 <div class="rail-end"><button data-do="device" class="device" title="扫描设备">${icon('printer',24)}<span class="scanner-caption"><b data-scanner-name></b><small><i aria-hidden="true"></i><span data-scanner-status></span></small></span>${icon('next',14)}</button>
 ${btn('go:settings',`<span class="avatar">${$('#avatarArt').innerHTML}</span>
 <span class="profile-copy"><strong class="profile-name"></strong><small>${titles.settings}</small></span>${icon('settings')}`,
 '','navbtn profile-settings'+(route==='settings'?' active':''),route==='settings'?'aria-current="page"':'')}</div>`
 syncProfileName()
 syncScannerBadge()
}
function topbar(){
 $('#top').innerHTML=`${btn('menu','','menu','flat collapse','aria-label="切换侧栏"')}<h1>${titles[route]}</h1><div class="grow"></div>
 ${btn('about','本机运行','local','mode')}${btn('help','','help','flat','title="使用帮助" aria-label="使用帮助"')}`
}
function go(id,arg=null,asBlank=false){
 closeDialog(true)
 route=id;focus=arg;blank=asBlank
 if(route==='scan'&&!arg)newScan()
 if(route==='spark'&&!current?.questions){if(current)return resumePage(current);route='papers'}
 if(route==='quiz'&&!quiz)quiz=cloneFrom()
 if(route==='quiz')quiz.date=today()
 if(route==='date')practiceFilter='待复习'
 $('#app').classList.remove('drawer')
 render()
 if(route==='scan'&&!scanPage&&!busy)refreshScanners()
 $('#view').scrollTop=0
}
function render(){
 nav();topbar()
 const el=$('#view');el.className=route
 if(route==='quiz'){
  const pending=prepareLayers(checked().map(pageFor))
  if(pending){
   el.innerHTML='<div class="content loading-sources" role="status">正在载入练习题面…</div>'
   const placeholder=el.firstChild
   pending.then(()=>{if(placeholder.isConnected)render()}).catch(e=>{
    if(!placeholder.isConnected)return
    placeholder.innerHTML=empty('题面未能载入','go:quiz','重试')
    showError(e)
   })
   return
  }
 }
 if(route==='spark'){
  el.classList.toggle('multiple',examPages(current).length>1)
  el.innerHTML=examEditorBar(current)+'<iframe id="editor" title="实卷圈选与校对"></iframe>'
  revealPageNumber(el)
  mountEditor($('#editor'),current.id).catch(showError)
  return
 }
 el.innerHTML=`<div class="content">${({home,scan,book,papers,chart,quiz:builder,date:plan,settings})[route]()}</div>`
 if(route==='chart'||route==='home')bindTopicHighlights(el.querySelector('.twocol'))
 if(inExam()||(route==='scan'&&scanPage))revealPageNumber(el)
 if($('#keyState'))desktopSend('keyStatus')
 pickers.mount(el)
 if(route==='quiz'){refreshQuiz();refreshQuizSources();bindQuizPreview()}
}
function hero(){
 const h=new Date().getHours()
 const greeting=h<5?'夜深了':h<11?'早上好':h<14?'中午好':h<18?'下午好':'晚上好'
 const unfinished=catalog.filter(p=>!p.questions)
 const msg=!catalog.length?'先扫描第一张试卷':unfinished.length?'还有 <b>'+unfinished.length+'</b> 页试卷待处理':pending().length?`还有 <b>${pending().length}</b> 道题待确认`:(hasDraft()?'有一份校对草稿待提交':'今天的校对已经完成')
 return `<section class="hero"><div class="hero-copy"><h2>${greeting}，${esc(data.name)}<span>！</span></h2>
 <p>${msg}，${due().length?`今天可以复习 <b>${due().length}</b> 道错题。`:'今天暂无待复习的错题。'}</p>
 <div class="row">${btn('go:scan','扫描试卷','scan','primary tall')}${due().length?btn('practice','开始复习'+icon('right',17),'','white tall'):pending().length?btn('reviewNext','去核对'+icon('right',17),'','white tall'):unfinished.length?btn('go:papers','继续处理'+icon('right',17),'','white tall'):btn('go:book','查看错题本'+icon('right',17),'','white tall')}</div></div>
 <div class="hero-art">${$('#heroArt').innerHTML}</div></section>`
}
function metrics(){
 return `<section class="metrics panel">${[
  ['papers','试卷总数',paperCount(),'份','purple','go:papers'],
  ['book','收录错题',data.boxes.length,'道','blue','go:book'],
  ['date','今日待复习',due().length,'道','orange','go:date'],
  ['award','已掌握',mastered().length,'道','green','filter:已掌握']
 ].map(([ic,name,count,unit,color,act])=>`<button class="metric" data-do="${act}"><span class="tile ${color}">${icon(ic,24)}</span><div><small>${name}</small><b>${count}</b><span>${unit}</span></div></button>`).join('')}</section>`
}
const head=(title,act='',text='查看全部')=>`<div class="head"><h3>${title}</h3>${act?link(act,text):''}</div>`

const groups=()=>selections().topics
const topicColors=['#7966ee','#36b6a6','#f6ac44','#6898f4','#ef8097','#a38ad5','#89c264','#df8958','#48aecf','#c676bd','#6388a7','#c0a24f']
const topicColor=i=>topicColors[i]||`hsl(${(i*137.508)%360} 52% 61%)`
const topicAction=name=>'topic:'+esc(encodeURIComponent(name))
function donut(topics){
 let start=0
 const n=data.boxes.length
 // Keep the home summary short, with the entire remainder included in the total.
 const items=(topics||groups()).map(([name,count],i)=>({name,count,color:topicColor(i),action:topicAction(name)}))
 if(!topics&&items.length>5){
  const rest=items.splice(4)
  items.push({name:`其他 ${rest.length} 项`,count:rest.reduce((sum,item)=>sum+item.count,0),color:'#b8bfd2',action:'go:chart'})
 }
 const arcs=items.map(({count,color,action},i)=>{
  const len=count/n*100
  const gap=items.length>1?Math.min(.75,len*.12):0
  const svg=`<circle data-point="${i}" data-do="${action}" cx="70" cy="70" r="57" fill="none" stroke="${color}" stroke-width="16" pathLength="100" stroke-dasharray="${len-gap} 100" stroke-dashoffset="${-start}" transform="rotate(-90 70 70)"/>`
  start+=len;return svg
 }).join('')
 return `<div class="dist${items.length>5?' stacked':''}${items.length>13?' many':''}"><div class="ring"><svg viewBox="0 0 140 140" aria-hidden="true"><circle cx="70" cy="70" r="57" fill="none" stroke="#f3f4fa" stroke-width="16"/>${arcs}</svg><div><b>${n}</b><small>错题总数</small></div></div>
 <div class="legend">${items.map(({name,count,color,action},i)=>`<button data-point="${i}" data-do="${action}"><i style="background:${color}"></i><span>${esc(name)}</span><b>${count} 道</b></button>`).join('')||'<small>暂无错题</small>'}</div></div>`
}
function bindTopicHighlights(root){
 let active=null
 const highlight=target=>{
  const point=target?.closest('[data-point]')?.dataset.point
  if(point===active)return
  active=point
  root.classList.toggle('highlighting',point!=null)
  root.querySelectorAll('[data-point]').forEach(el=>el.classList.toggle('highlight',el.dataset.point===point))
 }
 root.addEventListener('pointerover',e=>highlight(e.target))
 root.addEventListener('pointerleave',()=>highlight(null))
 root.addEventListener('focusin',e=>highlight(e.target))
 root.addEventListener('focusout',()=>highlight(null))
}
function home(){
 return `${pageWarning()}${hero()}${metrics()}
 <div class="twocol"><section class="panel">${head('最近试卷','go:papers')}${paperCard()}</section>
 <section class="panel">${head('错题知识点分布','go:chart','查看分析')}${donut()}</section></div>
 <section class="panel latest">${head('错题速览','go:book','进入错题本')}${data.boxes.length?`<div class="quick">${data.boxes.slice(0,3).map(b=>`<button data-do="detail:${b.key}"><div class="row">${tag(esc(meta(b).topic),'purple')}<small>${meta(b).title}</small></div><div class="cut">${crop(b)}</div></button>`).join('')}</div>`:empty('还没有错题','go:spark','圈选试题')}</section>`
}


function empty(text,act,label='去校对'){
 return `<div class="empty">${icon('book',32)}<p>${text}</p>${act?btn(act,label,'','soft'):''}</div>`
}
const tabs=(actions,active,prefix)=>`<div class="tabs">${actions.map(a=>btn(prefix+':'+a,a,'',active===a?'chosen':'')).join('')}</div>`
const searchbar=(id,ph,val='')=>`<div class="search">${icon('search')}<input type="search" id="${id}" value="${esc(val)}" placeholder="${ph}" aria-label="${ph}"></div>`
const opt=(value,name,current)=>`<option value="${esc(value)}"${String(value)===String(current)?' selected':''}>${name}</option>`
const lead=(name,text,buttons='')=>`<div class="splitrow lead"><div><h2>${name}</h2><p>${text}</p></div><div class="row">${buttons}</div></div>`

function book(){
 const list=bookSelection()
 return `${lead('我的错题',`共 ${data.boxes.length} 道，涉及 ${new Set(data.boxes.map(b=>pageFor(b).group)).size} 份试卷${hasDraft()?' · 清单内待核对题目未收录':''}`,`<small class="output-scope">空白练习 · ${list.length} 题</small>`+
    outputButtons('exportBook','printBook',!!list.length)+moreActions(btn('bookQuiz','自选题目与排版','quiz')+btn('reviewNext','圈选修改','scan')))}
 <section class="book-tools"><div class="splitrow">${tabs(['全部','已安排','待复习','已掌握','已收藏'],filter,'filter')}${tabs(['批改卷','空白题'],clean?'空白题':'批改卷','view')}</div>
 <div class="row">${searchbar('bookSearch','搜索题号、知识点或题目内容',search)}
 <select id="topic" aria-label="知识点">${opt('全部','全部知识点',topic)+groups().map(([t])=>opt(t,esc(t),topic)).join('')}</select></div></section>
 <div id="books">${bookCards(list)}</div>`
}
const searchText=t=>t.normalize('NFKC').replaceAll('－','-').replaceAll('−','-').replace(/\s/g,'').toLowerCase()
function match(text,q){return searchText(text).includes(searchText(q))}
function bookSelection(){
 const index=selections(),query=searchText(search)
 const list=topic==='全部'?index.boxes:index.byTopic.get(topic)||[]
 return list.filter(b=>{
  if(filter!=='全部'&&filter!==status(b)&&!(filter==='已收藏'&&record(b).star))return false
  if(!query)return true
  if(!index.searchText.has(b.key)){
   const m=meta(b),p=pageFor(b)
   index.searchText.set(b.key,searchText([b.id,m.title,pageName(p),p.subject,m.keywords,m.topic,m.instruction,record(b).note].join(' ')))
  }
  return index.searchText.get(b.key).includes(query)
 })
}
function printBook(pdf){
 const list=bookSelection()
 if(!list.length)return toast('当前筛选没有可打印的错题')
 return withSources(list.map(pageFor),()=>outputPlan(composePlan(mixRows(list),null,{...sheetDefaults(),answers:false}),pdf)).catch(showError)
}
function bookCards(list=bookSelection()){
 const scope=$('.book .output-scope')
 if(scope)scope.textContent='空白练习 · '+list.length+' 题'
 for(const button of $$('.book .output-pdf,.book .output-print'))button.disabled=!list.length
 if(!list.length)return `<div class="panel">${data.boxes.length?empty('没有匹配的题目','filter:全部','清除筛选'):empty('试卷中暂未选题','go:spark','圈选错题')}</div>`
 return list.map(b=>{
  const m=meta(b)
  return `<article class="panel entry"><div class="splitrow"><div class="row">${tag(pageFor(b).subject,'purple')}<h3>${esc(m.topic)}</h3>${stateTag(b)}</div>
  <button data-do="star:${b.key}" class="star ${record(b).star?'lit':''}" title="${record(b).star?'取消收藏':'收藏'}">${icon('star',20)}</button></div>
  <button class="snippet" data-do="detail:${b.key}" aria-label="查看${m.title}">${crop(b,clean)}</button>
  <div class="entry-foot"><small>${esc(pageName(pageFor(b)))} · ${m.title}</small><div class="row">${b.ok?btn('detail:'+b.key,'查看详情','','link'):btn('edit:'+b.key,'去确认','spark','link')}${icon('next',14)}</div></div></article>`
 }).join('')
}
function chooseFilter(f,t='全部'){
 search='';topic=t;filter=f;go('book')
}
function detail(key,showClean=clean){
 current=pageFor(get(key))
 const b=get(key),m=meta(b),r=record(b)
 dialogKey=b.key
 modal(`${esc(m.topic)}　${m.title}`,`<div class="splitrow">${stateTag(b)}${tabs(['批改卷','空白题'],null,'detailView')}</div>
 <div class="detail-question detail-views">${crop(b)}${crop(b,true)}</div>
 <div class="block splitrow"><small>题目来源　${esc(pageName(pageFor(b)))}</small>${findQ(b.id,b.pid)?btn('editText:'+b.id,'校正题面','quiz','link'):''}</div>
 ${r.reviewLegacy?`<div class="notice" role="status"><span>此题号有多个选框。已沿用旧版的笔记和复习记录，请核对归属。</span>${btn('verifiedNote:'+key,'已核对','good','link')}</div>`:''}
 <details class="answer"><summary>参考答案与解析</summary><h3>${esc(m.answer||'请对照原卷核对')}</h3><p>${esc(m.explain)}</p></details>
 <label class="control"><strong>错因笔记</strong><textarea aria-label="错因笔记" id="note" rows="3" maxlength="300" placeholder="记录孩子的解题思路或易错点，输入自动保存">${esc(r.note)}</textarea></label>`,
 btn('edit:'+key,'重新圈选','scan')+(b.ok?btn('master:'+key,mastery(b)?'移回待复习':'标为已掌握','good','soft')+btn('close','完成','','primary'):btn('edit:'+key,'去校对确认','pencil','primary')))
 setDetailView(showClean?'空白题':'批改卷')
}
// Keep both crops mounted. Reopening the dialog on each click would replay
// its entrance animation and reset focus, the explanation and scroll position.
function setDetailView(mode){
 const views=$('.detail-views')
 if(!views)return
 views.classList.toggle('show-blank',mode==='空白题')
 for(const button of $$('.dialog [data-do^="detailView:"]')){
  const selected=button.dataset.do==='detailView:'+mode
  button.classList.toggle('chosen',selected)
  button.setAttribute('aria-pressed',selected)
 }
}
function formatControls(s){
 return `<div class="settings-row">答题留白<select id="space" aria-label="答题留白">${opt(0,'自动紧凑',s.space)+opt(60,'标准',s.space)+opt(120,'宽松',s.space)}</select></div>`+
 [['showNumber','保留原卷题号'],['answers','附独立答案页']].map(([id,label])=>`<label class="settings-row">${label}<input class="switch" type="checkbox" id="${id}" ${s[id]?'checked':''}></label>`).join('')
}
window.addEventListener('beforeprint',()=>{
 if(route==='quiz'&&!$('.dialog')&&quiz.keys.length&&!$('#prints').firstChild)$('#prints').innerHTML=preview()
})
window.addEventListener('afterprint',()=>{$('#prints').innerHTML=''})


function plan(){
 const list=checked().filter(b=>status(b)===practiceFilter)
 return `${lead('我的复习计划','完成练习后自行核对。还需练习的题会安排在 '+data.days+' 天后再做。',btn('go:settings','复习设置','settings'))}
 <section class="panel practice-banner">
 <div class="row"><span class="tile purple">${icon('date',26)}</span><div><small>${dateLabel(today())} · 今日任务</small><h2>${due().length?`${due().length} 道错题待复习`:'今天的复习已完成'}</h2></div></div>
 <div>${due().length?btn('practice','开始复习','play','primary tall'):checked().length?btn('practice:all','再练一遍','reset','primary'):btn('go:spark','校对错题','pencil','primary')}</div>
 </section>
 <section class="panel">${tabs(['待复习','已安排','已掌握'],practiceFilter,'plan')}
 <div class="block">${list.map(b=>`<div class="plan-row">
 <div class="row"><span class="tile ${mastery(b)?'green':'purple'}">${icon(mastery(b)?'good':'book',20)}</span>
 <div><h4>${esc(meta(b).topic)}</h4><small>${meta(b).title} · 已练 ${record(b).count||0} 次</small></div></div>
 <div class="mini">${crop(b,true)}</div><small>${mastery(b)?'已掌握':record(b).date>today()?dateLabel(record(b).date)+' 再练':'今天'}</small>
 ${btn('practice:'+b.key,'单题练习','','soft')}</div>`).join('')||empty('这里暂时没有题目','go:book','查看错题本')}</div></section>`
}
function practice(arg){
 const list=arg==='all'?checked():arg?[get(arg)]:due()
 if(!list.length)return toast('暂时没有要复习的题目')
 study={list,pos:0,yes:0}
 practiceCard(false)
}
function practiceCard(show){
 let {list,pos,yes}=study
 if(pos===list.length){
  modal('本次练习完成',`<div class="empty"><span class="tile green">${icon('award',26)}</span><h2>完成了 ${pos} 道题</h2><p>已掌握 ${yes} 道${yes<pos?`，另外 ${pos-yes} 道安排在 ${data.days} 天后复习。`:'。'}</p></div>`,btn('go:date','查看计划')+btn('go:home','返回首页','','primary'),'small')
  return
 }
 const b=list[pos],m=meta(b)
 modal('错题重练',`<div class="splitrow">${tag(esc(m.topic),'purple')}<small>第 ${pos+1} / ${list.length} 题</small></div>
 <div class="bar"><div style="width:${(pos+1)*100/list.length}%"></div></div>
 <h4>${esc(m.instruction)}</h4><div class="detail-question">${crop(b,true)}</div>
 ${show?`<div class="answer"><small>参考答案</small><h3>${esc(m.answer||'请对照原卷核对')}</h3><p>${esc(m.explain)}</p>${record(b).note?`<p>笔记　${esc(record(b).note)}</p>`:''}</div>`:`<p class="block">请先在纸上作答，完成后查看答案，自行核对。</p>`}`,
 show?btn('grade:no','再练一次','reset')+btn('grade:yes','已掌握','good','primary'):btn('reveal','查看答案','eye','primary'))
}
function grade(ok){
 const b=study.list[study.pos++],d=new Date()
 d.setDate(d.getDate()+data.days)
 update(b,{learned:ok,date:ok?'':today(d),count:(record(b).count||0)+1})
 if(ok)study.yes++
 render();practiceCard(false)
}
function chart(){
 const topics=groups(),n=checked().length,learned=mastered(),done=new Map()
 for(const b of learned){
  const name=meta(b).topic
  done.set(name,(done.get(name)||0)+1)
 }
 const rate=n?Math.round(learned.length/n*100)+'%':'—'
 return `${lead('学习概况',`依据 ${paperCount()} 份试卷和本机复习记录统计`,btn('go:date','复习计划','date','primary'))}
 ${metrics()}<div class="twocol topic-panels">
 <section class="panel"><div class="head"><h3>知识点掌握情况</h3><small>掌握率 ${rate}</small></div>
 <div class="knowledge-list">${topics.map(([name,total],i)=>{
 const count=done.get(name)||0
 return `<button class="knowledge" data-point="${i}" data-do="${topicAction(name)}" style="--point:${topicColor(i)}">
 <strong>${esc(name)}</strong><span class="bar"><span style="width:${count/total*100}%"></span></span>
 <small>已掌握 <b>${count} / ${total}</b> 道</small></button>`
 }).join('')||empty('暂无统计记录')}</div></section>
 <section class="panel"><div class="head"><h3>错题知识点分布</h3><small>${topics.length} 个知识点</small></div>${donut(topics)}</section></div>
 <section class="panel">${head('复习建议')}
 <div class="splitrow"><p>${due().length?'可以先练习'+[...new Set(due().map(b=>esc(meta(b).topic)))].join('、')+'，并记录易错点。':n?'今天没有待复习的题目，可以查看已安排的练习。':'请先确认错题，再开始复习。'}</p>${due().length?btn('practice','开始复习','play','soft'):btn('go:book','查看错题本','','soft')}</div></section>`
}

let modalBack=null
function modal(title,body,actions='',cls=''){
 moreActions.close()
 $('#toast').classList.remove('on')
 if(!$('#layer').firstChild)modalBack=document.activeElement
 // Keep the exact preview, including its temporary choices, behind preflight.
 const shade=$('#layer').firstElementChild
 const previous=shade?.previousPreview||((cls==='print-check'||cls==='quiz-review'||cls.includes('task-error'))&&shade?.querySelector('.mixed-preview')
  ?{shade,focus:document.activeElement}:null)
 $('#layer').innerHTML=`<div class="shade"><section role="dialog" aria-modal="true" aria-labelledby="mod-title" class="dialog ${cls}"><div class="splitrow modhead"><h3 id="mod-title">${title}</h3>${btn('close','','close','flat','aria-label="关闭"')}</div>
 <div class="modbody">${body}</div>${actions?`<div class="modfoot">${actions}</div>`:''}</section></div>`
 $('#layer').firstElementChild.previousPreview=previous
 pickers.mount($('#layer'))
 $('.modhead .btn').focus({preventScroll:true})
}
function closeDialog(all=false){
 pickers.close()
 const previous=$('#layer').firstElementChild?.previousPreview
 if(previous&&!all){
  $('#layer').replaceChildren(previous.shade)
  if(previous.focus?.isConnected)previous.focus.focus({preventScroll:true})
  return
 }
 resetPDFDialog()
 $('#layer').replaceChildren()
 if(modalBack?.isConnected)modalBack.focus({preventScroll:true})
 modalBack=null

}

function help(){
 modal('使用帮助',`<div class="help-steps">${[
 ...(nativeKeychain?[['key','设置 DeepSeek API Key','在「系统设置」中填写并保存到本机'+vaultName+'。也可以在识别时仅输入一次。']]:[]),
 ['scan','扫描试卷','通过 USB 或局域网连接彩色平板扫描仪，点击设备名称可切换或检测。也可以导入图片。核对正文已去掉个人资料，点击「识别错题」。扫描完成后也可添加原版 PDF 或图片。'],
 ['spark','AI 匹配原题','识别前添加原版 PDF 或图片，核对两份正文后勾选一次。DeepSeek 会按页匹配，识别和匹配均按用量计费。自动匹配失败时可在校对页重试本页。识别后补传的原版可在「试卷管理」的「更多操作」中点「AI 匹配原题」。已有结果时点「查看匹配结果」，可直接在本机查看。'],
 ['papers','多页试卷','点试卷名称展开或收起，点第几页缩略图就打开那一页。校对时点顶部页码切换，修改会自动保存为草稿。要一次识别多页，续扫完成后选「处理整卷」，核对正文，再点「整卷识别」。'],
 ['pencil','校对错题','有原版时，左侧调整选框，右侧同步显示原版。用「框选」或「圈选」补题。修改选框后可在清单底部恢复预选，也可按 '+shortcutKey+'Z 撤销。收录后可在错题本校正题面。点顶部「预览」选择原题或 AI 整理，调整排版请在预览中选「更多操作」。'],
 ['trash','删除与恢复试卷','在「试卷管理」点「更多操作」中的「删除整卷」，核对卷名、页数和错题数后确认。扫描原件、附件、错题和关联记录都会保留，不会自动清理。需要找回时，点「历史已删除」，找到试卷并点「恢复整卷」。'],
 ['book','整理错题','点「完成校对」把本页清单收录到错题本，保存后留在校对页。需要看卷面时再点右上角的「预览」。在错题本中可以收藏、记错因、核对答案。'],
 ['date','让孩子重做','按复习计划看空白题，做完再看解析。选择是否掌握，系统会更新下次复习日期。'],
 ['quiz','打印练习卷','已关联 PDF 或图片的页面默认使用原卷原题，其他页使用 AI 整理。智能组卷中，点题干定位预览，点预览定位题卡。两侧都可以切换原题和 AI。打乱后点「更多操作 → 恢复初始顺序」可保留当前选题和题面。点「恢复默认题面」可恢复校对时的选择。点「待核对」可逐题对照原图，核实后确认，也可改用原题。点「已核对 → 重新提醒」可撤销确认。点击「卷面设置」调整标题和留白。最后点「导出 PDF」保存到本机，或点「直接打印」选择打印机。']
 ].map(([ic,note,body])=>`<div class="row"><span class="tile purple">${icon(ic,20)}</span><div><h4>${note}</h4><p>${body}</p></div></div>`).join('')}</div>`,btn('go:settings','系统设置')+btn('correct','校对错题','pencil','primary'))
}

function action(act){
 const [a,k]=act.split(':')
 switch(a){
  case 'go':if(k==='spark')return openEditor(ready().find(p=>draft(p).some(b=>!b.ok))?.id||(current?.questions?current.id:ready()[0]?.id));if(k==='book'){chooseFilter('全部');return}go(k);break
  case 'correct':openEditor(k||current?.id,true);break
  case 'edit':current=pageFor(get(k));go('spark',get(k));break
  case 'editorBlank':go('spark',null,true);break
  case 'menu':
   if(matchMedia('(max-width:780px)').matches)$('#app').classList.toggle('drawer')
   else $('#app').classList.toggle('compact')
   break
  case 'device':device();break
  case 'about':about();break
  case 'help':help();break
  case 'close':closeDialog();break

  case 'paperView':showPaper(k==='空白卷'?'clean':'marked');break
  case 'topic':chooseFilter('全部',decodeURIComponent(k));break
  case 'filter':chooseFilter(k);break
  case 'view':clean=k==='空白题';render();break
  case 'detail':detail(k);break
  case 'detailView':setDetailView(k);break
  case 'verifiedNote':{
   update(get(k),{reviewLegacy:false})
   $('.dialog [data-do^="verifiedNote:"]')?.closest('.notice')?.remove()
   break
  }
  case 'star':{
   const b=get(k);update(b,{star:!record(b).star})
   $('#books').innerHTML=bookCards()
   toast(record(b).star?'已收藏':'已取消收藏');break
  }
  case 'master':{
   const b=get(k);update(b,{learned:!mastery(b),date:''})
   closeDialog();render();toast(mastery(b)?'已标为掌握':'已移回待复习');break
  }
  case 'exportBook':case 'printBook':return printBook(a==='exportBook')
  case 'bookQuiz':quiz={...sheetDefaults(),keys:bookSelection().map(b=>b.key)};return go('quiz')
  case 'quizSettings':return openQuizSettings()
  case 'applyQuizSettings':return applyQuizSettings()
  case 'restoreQuizOrder':return restoreQuizOrder()
  case 'resetQuizSources':
   quizChoices().clear()
   refreshQuiz()
   return toast('已恢复校对时的默认题面，选题和顺序保持不变')
  case 'reviewQuiz':return reviewQuiz(Number(k))
  case 'reviewPending':return startReview(quizPlan)
  case 'toggleAll':
   quiz.keys=quiz.keys.length===checked().length?[]:$$('.quiz-pick [data-key]').map(t=>t.dataset.key)
   refreshQuiz();refreshQuizSources();break
  case 'smart':quiz.keys=(due().length?due():checked()).map(b=>b.key);refreshQuiz({reorder:true});refreshQuizSources();toast(due().length?'已选择今天待复习的题目':'已选择全部确认题');break
  case 'shuffle':{
   const prev=quiz.keys.join()
   if(quiz.keys.length<2){toast('选两道以上的题才能打乱顺序');break}
   for(let i=quiz.keys.length-1;i>0;i--){
    const j=Math.floor(Math.random()*(i+1))
    ;[quiz.keys[i],quiz.keys[j]]=[quiz.keys[j],quiz.keys[i]]
   }
   if(quiz.keys.join()===prev)quiz.keys.push(quiz.keys.shift())
   refreshQuiz({reorder:true});toast('已打乱顺序，可在「更多操作」中恢复');break
  }
  case 'print':case 'pdfExport':if(quiz.keys.length)shitiPrint(a==='pdfExport');break
  case 'practice':practice(k);break
  case 'plan':practiceFilter=k;render();break
  case 'reveal':practiceCard(true);break
  case 'grade':grade(k==='yes');break

  case 'editText':return editText(k)
  case 'saveText':saveText();break
  case 'resetText':editText(editingId,true);break
  default:handleLive(a,k).catch(showError)

 }
}
document.addEventListener('click',e=>{
 const el=e.target.closest('[data-do]')
 if(busy||$('#working'))return
 if(e.target.matches('#layer > .shade')){
  if(!e.target.querySelector('.task-error'))closeDialog()
  return
 }
 if($('#app').classList.contains('drawer')&&!e.target.closest('#rail')&&!e.target.closest('[data-do="menu"]')){$('#app').classList.remove('drawer');return}
 if(el&&!el.disabled)action(el.dataset.do)
})
document.addEventListener('input',({target:t})=>{
 if(t.id==='paperSearch')$('#papersList').innerHTML=paperList(t.value)
 if(t.id==='bookSearch'){search=t.value;$('#books').innerHTML=bookCards()}
 if(t.id==='note')update(get(dialogKey),{note:t.value})
 if(t.id==='student'&&t.value.trim()){
  data.name=t.value.trim();if(quiz)quiz.name=data.name==='同学'?'':data.name;save()
  syncProfileName()
 }
})
document.addEventListener('change',({target:t})=>{
 if(t.id==='student')t.value=data.name
 if(t.id==='topic'){topic=t.value;$('#books').innerHTML=bookCards()}
 if(t.dataset.key){
  const k=t.dataset.key
  quiz.keys=$$('.quiz-pick [data-key]:checked').map(input=>input.dataset.key)
  refreshQuiz({key:t.checked?k:null});refreshQuizSources()
 }
 if(['answers','showNumber','space'].includes(t.id)){
  const v=t.type==='checkbox'?t.checked:Number(t.value)
  if(route!=='quiz'){
   if(t.id==='space')data.spaceChosen=true
   data[t.id]=v
   if(quiz)quiz[t.id]=v
   save()
  }
 }
 if(['days','provider'].includes(t.id)){data[t.id]=t.id==='days'?Number(t.value):t.value;save()}
})
document.addEventListener('keydown',e=>{
 if($('#working')){
  if(['Escape','Tab','Enter',' '].includes(e.key))e.preventDefault()
  return
 }
 if(e.key==='Escape'){
  if($('.dialog'))closeDialog()
  else $('#app').classList.remove('drawer')
 }
 if(e.key==='Tab'&&$('.dialog')){
  const allowed=$$('.dialog :is(button,input,summary,select,textarea):not(:disabled):not([hidden])').filter(el=>!el.closest('[hidden]'))
  if(!allowed.includes(document.activeElement)||(!e.shiftKey&&document.activeElement===allowed.at(-1))||(e.shiftKey&&document.activeElement===allowed[0])){
   e.preventDefault();allowed[e.shiftKey?allowed.length-1:0].focus()
  }
 }
})


let editingId=null
function fields(sheet,id){
 const i=current.questions.findIndex(q=>q.id===id)
 return Array.from(sheet.querySelectorAll(':scope > svg')[i].querySelectorAll('text')).filter(t=>!t.closest('.origNum'))
}

function fillSheet(sheet,id,lines){
 const fresh=correctedSheet(current)
 fields(fresh,id).forEach((node,i)=>node.textContent=lines[i])
 displayTypography(fresh,current)
 sheet.replaceChildren(...fresh.childNodes)
}

function editText(id,reset=false){
 const b=findQ(id)
 if(!b)return
 if(!current.original){
  const page=current,dialog=$('.dialog')
  return prepareLayers([page]).then(()=>{
   if(current===page&&dialog===$('.dialog'))editText(id,reset)
  })
 }
 editingId=id
 const shown=!reset&&data.corrections[current.id+':'+id]||defaults(id)
 const preview=correctedSheet(current)
 preview.id='workSheet'
 fillSheet(preview,id,shown.lines)
 $('#workSheet')?.remove()
 $('#art').append(preview)
 modal('校正题面 · '+b.title,`<div class="fix-pair">
 <div><small>扫描原题</small><div class="fix-figure">${crop(b)}</div></div>
 <div><small>空白题预览</small><div class="fix-figure">${crop(b,true,false,'workSheet')}</div></div>
 </div>
 <p class="helper">逐项校对印刷文字和数学符号。保留原有空格和行长，改动数字时请同步修改答案。</p>
 <div class="fix-fields">${shown.lines.map((line,i)=>`<input aria-label="题面第 ${i+1} 项" value="${esc(line)}" maxlength="2000" ${line.length>10?'class="line"':''}>`).join('')}</div>
 <label class="control">参考答案<input id="fixAnswer" value="${esc(shown.answer)}" maxlength="2000"></label>
 <label class="control">解题思路<textarea id="fixNotes" rows="2" maxlength="2000">${esc(shown.explain)}</textarea></label>`,btn('resetText','还原原题','reset','flat')+'<div class="grow"></div>'+btn('close','取消')+btn('saveText','保存校正','tick','primary'),'large fix')
 const page=current,form=$('.fix-fields')
 const update=()=>fillSheet(preview,id,Array.from(form.querySelectorAll('input'),el=>el.value))
 form.addEventListener('input',update)
 prepareTypography(page)?.then(()=>{
  if(current===page&&form.isConnected&&preview.isConnected)update()
 })
}
function saveText(){
 const id=editingId
 const lines=$$('.fix-fields input').map(el=>el.value)
 if(lines.some(t=>!t.trim()))return toast('请补全空白题面')
 data.corrections[current.id+':'+id]={lines,answer:$('#fixAnswer').value.trim(),explain:$('#fixNotes').value.trim()}
 selections().searchText.clear()
 save()
 applyCorrections(document)
 if(route==='spark'){
  const editor=$('#editor').contentDocument
  applyCorrections(editor)
  if(!editor.body.classList.contains('comparing'))editor.querySelector('#blank').click()
 }else{
  render()
 }
 closeDialog()
 if(route!=='spark'&&get(dialogKey)?.id===id){
  detail(dialogKey,true)
 }
 toast('已更新空白题和练习卷')
}
