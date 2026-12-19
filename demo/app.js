
const $=s=>document.querySelector(s), $$=s=>Array.from(document.querySelectorAll(s))
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const clone=o=>JSON.parse(JSON.stringify(o))
const paths={
 home:'M3 10 12 3l9 7v9q0 2-2 2H5q-2 0-2-2ZM9 16h6',
 scan:'M3 8V5q0-2 2-2h3m8 0h3q2 0 2 2v3M3 16v3q0 2 2 2h3m8 0h3q2 0 2-2v-3M2 12h20M8 8h8M8 16h5',
 spark:'M10 4C9 10 8 11 2 12.5c6 1.5 7 2.5 8 8.5 1.5-6 2.5-7 8-8.5C12.5 11 11.5 10 10 4ZM18.7 2v6m-3-3h6M19 17v4m-2-2h4',
 papers:'M3 6v13a2 2 0 0 0 2 2h12M7 3h9l5 5v9H7ZM16 3v5h5M11 12h6',
 book:'M4 5q0-2 2-2h13a1 1 0 0 1 1 1v13H6a2 2 0 0 0 0 4h14M4 5v14M8 3v14M12 8h4m-4 4h3',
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
const PAPER='第五单元达标测试', TIME='2026-12-18', NAME='二年级数学 · 第五单元'
const INFO={
 '1':['口算加法','8，10，45，45，8，53','把 18 拆成 10 和 8，先算 35＋10＝45，再算 45＋8＝53。','18＋35'],
 '2':['口算减法','57，57，53，50，3，50，3，53','先减整十再减个位，也可以先将十位和个位分别相减，再相加。','87－34'],
 '3':['比多比少','44，17','58－14＝44，34－17＝17。求相差多少，两次都用大数减去小数。','58 比 14 多，17 比 34 少'],
 '4':['统计表','21 人','全班有 25＋20＝45（人），其中男生有 24 人，所以女生有 45－24＝21（人）。','苗苗调查 游泳 表一 表二 男生 女生'],
 '5':['加减法','51，62','17＋34＝51，81－19＝62。','加数 被减数 和 差'],
 '6':['找规律','第一行 66，88，99　第二行 50，34，26','第一行每次加 11，第二行每次减 8。','33，44，55，82，74，66'],
 '7-1':['比较大小','＞','35＋17＝52，52 大于 50。','35＋17 ○ 50'],
 '7-2':['比较大小','＜','36＋45＝81，81 小于 90。','36＋45 ○ 90'],
 '7-3':['比较大小','＜','左边是 78，右边是 79。两边都有 55，直接比较 23 和 24 也可以。','23＋55 ○ 55＋24'],
 '7-4':['比较大小','＞','41＋23＝64，64 大于 60。','41＋23 ○ 60'],
 '7-5':['比较大小','＞','24＋66＝90，90 大于 80。','24＋66 ○ 80'],
 '7-6':['比较大小','＝','72－18＝54，82－28＝54。右边的被减数和减数都增加了 10，所以差不变。','72－18 ○ 82－28']
}
const findQ=id=>QUESTIONS.find(q=>q.id===id)
function meta(b){
 const q=findQ(b.id)
 const [topic,answer,explain,keywords]=INFO[q?.id]||['人工圈选','','','']
 const fix=data.corrections[q?.id]
 return {topic,answer:fix?.answer??answer,explain:fix?.explain??explain,keywords:keywords+(fix?.lines.join(' ')||''),title:q?.title||(b.poly?'自由选区':'矩形选区'),instruction:q?.instruction||'请完成下列题目。'}
}
const baseArt=new DOMParser().parseFromString(EDITOR,'text/html').querySelector('#art')
$('#defs').append(document.importNode(baseArt,true))
let unnumbered=$('#blankSheet').cloneNode(true)
unnumbered.id='unnumbered'
unnumbered.querySelectorAll('.origNum').forEach(e=>e.remove())
$('#art').append(unnumbered)
let uid=0
const PAGE={x:0,y:0,w:900,h:1034.623431}
function crop(b=PAGE,clean=false,hide=false){
 const id='clip'+ ++uid
 const shape=b.poly?`<polygon points="${b.poly.map(([u,v])=>[b.x+b.w*u,b.y+b.h*v].join(',')).join(' ')}"/>`:`<rect x="${b.x}" y="${b.y}" width="${b.w}" height="${b.h}"/>`
 const mask=`<defs><clipPath id="${id}">${shape}</clipPath></defs>`
 return `<svg aria-hidden="true" class="sheet-img" viewBox="${[b.x,b.y,b.w,b.h].join(' ')}">${mask}<use href="#${clean?(hide?'unnumbered':'blankSheet'):'markedSheet'}" ${mask?`clip-path="url(#${id})"`:''}/></svg>`
}


const STORAGE='paper.shiTi.ui.v3'
function initial(){
 const boxes=QUESTIONS.filter(q=>q.status!=='none').map(({id,x,y,w,h,status},i)=>({id,x,y,w,h,key:i+1,kind:status==='cross'?'ai':'uncertain',ok:status==='cross'}))
 return {boxes,draft:null,notes:{},corrections:{},name:'同学',provider:'DeepSeek',space:60,answers:false,showNumber:false,days:2}
}
let data=initial(),persistent=true
try{const saved=JSON.parse(localStorage.getItem(STORAGE));if(saved?.boxes)data={...data,...saved}}catch{persistent=false}
function save(){
 try{localStorage.setItem(STORAGE,JSON.stringify(data))}catch{persistent=false;toast('此浏览器限制存储，本次更改只在当前页保留')}
}
let route='home',focus=null,blank=false,timer,scanStep=0,scanTimer,scanSize='A4',filter='全部',search='',topic='全部',clean=false,quiz=null,study=null,practiceFilter='待复习',dialogKey=null,detailClean=false
const get=k=>data.boxes.find(b=>b.key===Number(k))
const checked=()=>data.boxes.filter(b=>b.ok)
const draft=()=>data.draft??data.boxes
const pending=()=>draft().filter(b=>!b.ok)
const code=b=>findQ(b.id)&&!data.boxes.some(o=>o.key<b.key&&o.id===b.id)?b.id:'custom-'+[b.key,b.x,b.y,b.w,b.h].join('/')
const record=b=>data.notes[code(b)]||{}
const update=(b,p)=>{data.notes[code(b)]={...record(b),...p};save()}
const mastery=b=>!!record(b).learned
const mastered=()=>checked().filter(mastery)
const due=()=>checked().filter(b=>!mastery(b)&&(!record(b).date||record(b).date<=today()))
const status=b=>!b.ok?'待确认':mastery(b)?'已掌握':record(b).date>today()?'已安排':'待复习'
const stateTag=b=>tag(status(b),!b.ok?'orange':mastery(b)?'green':'purple')
const cloneFrom=()=>({title:'数学错题练习卷',space:data.space,answers:data.answers,showNumber:data.showNumber,name:data.name,date:today(),keys:checked().map(b=>b.key)})
function toast(msg){
 clearTimeout(timer);$('#toast').textContent=msg;$('#toast').classList.add('on')
 timer=setTimeout(()=>$('#toast').classList.remove('on'),2500)
}
function paperStart(){return {boxes:clone(draft()),focus:focus?.id??null,focusKey:focus?.key??null,blank}}
function paperDraft(bs){
 data.draft=JSON.stringify(bs)===JSON.stringify(data.boxes)?null:clone(bs)
 save();nav()
}
function paperCommit(bs){
 data.boxes=clone(bs);data.draft=null;save()
 quiz=null;study=null;filter='全部';search='';topic='全部'
 go('book')
 toast(bs.length?`已更新错题本，共 ${bs.length} 道题`:'已从错题本移除此页的选题')
}
const titles={home:'首页',scan:'扫描试卷',spark:'AI 校对',papers:'试卷管理',book:'错题本',quiz:'智能组卷',date:'复习计划',chart:'学情分析',settings:'系统设置'}
const logo=`<svg viewBox="0 0 43 43" width="39" height="39" aria-hidden="true">
<defs><linearGradient id="brandGrad" x2="1" y2="1"><stop stop-color="#9688ff"/><stop offset="1" stop-color="#5a43de"/></linearGradient></defs>
<rect x="4" y="6" width="28" height="34" rx="7" fill="#c2b8ff" transform="rotate(-12 18 23)"/>
<rect x="9" y="3" width="30" height="35" rx="7.5" fill="url(#brandGrad)" transform="rotate(5 24 20)"/>
<path d="m16 19 5.1 5.6L31.5 14" fill="none" stroke="white" stroke-linecap="round" stroke-linejoin="round" stroke-width="3.8"/></svg>`
function nav(){
 const item=id=>btn('go:'+id,`<span>${titles[id]}</span>`+(id==='spark'&&(pending().length||data.draft)?`<em>${pending().length||'•'}</em>`:id==='book'&&data.boxes.length?`<em>${data.boxes.length}</em>`:''),id,'navbtn '+(route===id?'active':''),`title="${titles[id]}" ${route===id?'aria-current="page"':''}`)
 $('#rail').innerHTML=`<button class="brand" data-do="go:home">${logo}<b>拾题</b></button>
 <nav><small>工作台</small>${['home','scan','spark','papers'].map(item).join('')}
 <small>学习与复习</small>${['book','quiz','date','chart'].map(item).join('')}</nav>
 <div class="rail-end"><button data-do="device" class="device" title="扫描设备">${icon('printer',24)}<span><b>Epson L4266</b><small><i></i>演示设备</small></span>${icon('next',14)}</button>
 ${item('settings')}</div>`
}
function topbar(){
 $('#top').innerHTML=`${btn('menu','','menu','flat collapse','aria-label="切换侧栏"')}<h1>${titles[route]}</h1><div class="grow"></div>
 ${btn('about','演示模式','local','mode')}${btn('help','','help','flat','title="使用帮助" aria-label="使用帮助"')}
 <div class="split"></div><button class="profile" data-do="profile"><span class="avatar">${$('#avatarArt').innerHTML}</span><strong>${esc(data.name)}</strong>${icon('down',15)}</button>`
}
function go(id,arg=null,asBlank=false){
 clearTimeout(scanTimer);closeDialog()
 route=id;focus=arg;blank=asBlank
 if(route==='scan')scanStep=0
 if(route==='quiz'&&!quiz)quiz=cloneFrom()
 if(route==='quiz')quiz.date=today()
 if(route==='date')practiceFilter='待复习'
 $('#app').classList.remove('drawer')
 render()
 $('#view').scrollTop=0
}
function render(){
 nav();topbar()
 const el=$('#view');el.className=route
 if(route==='spark'){
  el.innerHTML='<iframe id="editor" title="实卷圈选与校对"></iframe>'
  $('#editor').srcdoc=EDITOR
  return
 }
 el.innerHTML=`<div class="content">${({home,scan,book,papers,chart,quiz:builder,date:plan,settings})[route]()}</div>`
 pickers.mount(el)
 if(route==="quiz")previewCount()
}
function hero(){
 const h=new Date().getHours()
 const greeting=h<5?'夜深了':h<11?'早上好':h<14?'中午好':h<18?'下午好':'晚上好'
 const msg=pending().length?`还有 <b>${pending().length}</b> 道题待确认`:(data.draft?'有一份校对草稿待提交':'今天的校对已经完成')
 return `<section class="hero"><div class="hero-copy"><h2>${greeting}，${esc(data.name)}<span>！</span></h2>
 <p>${msg}，${due().length?`今天可以复习 <b>${due().length}</b> 道错题。`:'今天暂无待复习的错题。'}</p>
 <div class="row">${btn('go:scan','扫描试卷','scan','primary tall')}${due().length?btn('practice','开始复习'+icon('right',17),'','white tall'):btn('go:book','查看错题本'+icon('right',17),'','white tall')}</div></div>
 <div class="hero-art">${$('#heroArt').innerHTML}</div></section>`
}
function metrics(){
 return `<section class="metrics panel">${[
  ['papers','试卷总数',1,'份','purple','go:papers'],
  ['book','收录错题',data.boxes.length,'道','blue','go:book'],
  ['date','今日待复习',due().length,'道','orange','go:date'],
  ['award','已掌握',mastered().length,'道','green','filter:已掌握']
 ].map(([ic,name,count,unit,color,act])=>`<button class="metric" data-do="${act}"><span class="tile ${color}">${icon(ic,24)}</span><div><small>${name}</small><b>${count}</b><span>${unit}</span></div></button>`).join('')}</section>`
}
const head=(title,act='',text='查看全部')=>`<div class="head"><h3>${title}</h3>${act?link(act,text):''}</div>`
function paperCard(full=false){
 const n=pending().length
 return `<article class="paper-card ${full?'large':''}">
 <button class="paper-cover" data-do="paper:marked" title="放大查看原卷">${crop()}</button>
 <div class="paper-meta"><div class="row tags">${tag('数学','purple')}${tag(data.draft?'校对草稿':n?n+' 道待确认':'已校对',data.draft||n?'orange':'green')}</div>
 <h3>${PAPER}</h3><p>二年级上册<span class="sep">·</span>${TIME.replaceAll('-','.')}<span class="sep">·</span>1 页</p>
 ${full?`<p>识别 12 个题目区域，已收录 ${data.boxes.length} 道${data.draft?'，选区修改尚未提交':''}</p>`:''}
 <div class="row paper-btns">${btn('correct',n||data.draft?'继续校对':'编辑选区','spark','soft')}${btn('paper:marked','查看原卷')}${full?btn('paper:clean','空白卷'):''}</div></div>
 </article>`
}
const colors=['#7966ee','#4cbdb0','#ffb657','#729af8','#f08799','#a391d1','#91c866','#df9466']
function groups(){
 const g={}
 data.boxes.forEach(b=>{const t=meta(b).topic;g[t]=(g[t]||0)+1})
 return Object.entries(g).sort((a,b)=>b[1]-a[1])
}
function donut(){
 let start=0
 const n=data.boxes.length, gs=groups()
 const arcs=gs.map(([topic,count],i)=>{
  const len=count/n*100
  const svg=`<circle cx="70" cy="70" r="57" fill="none" stroke="${colors[i]}" stroke-width="16" pathLength="100" stroke-dasharray="${len-(gs.length>1?0.85:0)} 100" stroke-dashoffset="${-start}" transform="rotate(-90 70 70)"/>`
  start+=len;return svg
 }).join('')
 return `<div class="dist"><div class="ring"><svg viewBox="0 0 140 140"><circle cx="70" cy="70" r="57" fill="none" stroke="#f5f5fc" stroke-width="16"/>${arcs}</svg><div><b>${n}</b><small>错题总数</small></div></div>
 <div class="legend">${gs.map(([name,count],i)=>`<button data-do="topic:${name}"><i style="background:${colors[i]}"></i>${name}<b>${count} 道</b></button>`).join('')||'<small>还没有记录</small>'}</div></div>`
}
function home(){
 return `${hero()}${metrics()}
 <div class="twocol"><section class="panel">${head('最近试卷','go:papers')}${paperCard()}</section>
 <section class="panel">${head('错题知识点分布','go:chart','查看分析')}${donut()}</section></div>
 <section class="panel latest">${head('错题速览','go:book','进入错题本')}${data.boxes.length?`<div class="quick">${data.boxes.slice(0,3).map(b=>`<button data-do="detail:${b.key}"><div class="row">${tag(meta(b).topic,'purple')}<small>${meta(b).title}</small></div><div class="cut">${crop(b)}</div></button>`).join('')}</div>`:empty('还没有错题','go:spark','圈选试题')}</section>`
}


function empty(text,act,label='去校对'){
 return `<div class="empty">${icon('book',32)}<p>${text}</p>${act?btn(act,label,'','soft'):''}</div>`
}
const tabs=(actions,active,prefix)=>`<div class="tabs">${actions.map(a=>btn(prefix+':'+a,a,'',active===a?'chosen':'')).join('')}</div>`
const searchbar=(id,ph,val='')=>`<div class="search">${icon('search')}<input type="search" id="${id}" value="${esc(val)}" placeholder="${ph}" aria-label="${ph}"></div>`
const opt=(value,name,current)=>`<option value="${esc(value)}"${String(value)===String(current)?' selected':''}>${name}</option>`
const lead=(name,text,buttons='')=>`<div class="splitrow lead"><div><h2>${name}</h2><p>${text}</p></div><div class="row">${buttons}</div></div>`
function papers(){
 return `${lead('我的试卷','共 1 份试卷，已扫描 1 页',btn('go:scan','扫描试卷','plus','primary'))}
 <section class="panel">${head('二年级上册')}${searchbar('paperSearch','搜索试卷名、学科或日期')}
 <div id="papersList" class="block">${paperCard(true)}</div></section>
 <section class="panel">${head('识别记录')}<div class="audit">
 ${[['scan','彩色扫描','Epson L4266 · 300 dpi'],['file','本地 OCR','识别 12 个题目区域'],['spark','DeepSeek','预选 4 道，含 1 道存疑'],['book','错题本',checked().length+' 道已确认']].map(([ic,title,sub])=>`<div class="row"><span class="tile purple">${icon(ic,21)}</span><div><h4>${title}</h4><small>${sub}</small></div></div>`).join('')}</div></section>`
}
function scan(){
 const stages=['放置试卷','检查扫描件','识别题目','人工校对']
 const scanning=scanStep===1,reading=scanStep===3,ready=scanStep===2,
 step=Math.floor((scanStep+1)/2)
 return `<section class="panel steps">${stages.map((t,i)=>`<div class="${i===step?'now':i<step?'done':''}"><span>${i<step?icon('tick',15):i+1}</span>${t}</div>`).join('')}</section>
 <div class="columns scan-layout">
 <section class="panel">${head('扫描设置')}
 <div class="control"><small>扫描设备</small><button class="choice selected" data-do="device">${icon('printer',23)}<div><h4>Epson L4266</h4><small>使用已扫描的试卷演示</small></div>${icon('info',17)}</button></div>
 <div class="control"><small>试卷规格</small>${tabs(['A4 单页','A3 对折'],scanSize==='A4'?'A4 单页':'A3 对折','size')}
 <p class="helper">${scanSize==='A4'?'将试卷正面朝下，紧贴扫描仪玻璃角标。':'每半张按 A4 分开扫，按阅读顺序排列。本次仅演示其中一页。'}</p></div>
 <div class="settings-row"><span>色彩与精度</span><strong>彩色 · 300 dpi</strong></div>
 <div class="settings-row"><span>试卷学科</span><strong>二年级数学</strong></div>
 <div class="settings-row"><span>老师的空白 PDF</span>${btn('teacher','未提供'+icon('help',15),'','link')}</div>
 <div class="settings-row"><span>识别方式</span><strong>本地 OCR + ${esc(data.provider)}</strong></div>
 <div class="notice">${icon('info',16)}<span>此处回放已有扫描和识别结果。不会操作扫描仪、上传试卷或消耗额度。</span></div>
 ${ready?`<div class="row block">${btn('startScan','重扫','reset')}${btn('recognize','识别错题','spark','primary grow tall')}</div>`:btn('startScan',reading?'正在识别…':scanning?'正在扫描…':'开始扫描演示','scan','primary wide tall block',scanStep?'disabled':'')}
 </section>
 <section class="panel scanner"><div class="splitrow"><h3>扫描预览</h3>${tag('第 1 页 · '+(ready?'已扫描':reading?'正在识别':scanning?'扫描中':'待扫描'),ready?'green':'purple')}</div>
 <div class="scan-board">${scanStep?`<button data-do="paper:marked" class="scan-result" ${ready?'':'disabled'}>${crop()}${ready?'':'<div class="scanner-line"></div>'}</button>`:`<div class="drop"><div>${$('#heroArt').innerHTML}</div><h3>${PAPER}</h3><p>已准备好上次扫描的数学卷</p></div>`}</div>
 <div class="splitrow"><small>${ready?'检查卷面方向和红笔批改是否清晰':reading?'正在回放本地 OCR 与 DeepSeek 识别结果…':'仅演示这一页试卷，重复扫描不会新增副本。'}</small>${ready?btn('paper:marked','放大查看','eye','link'):''}</div>
 </section></div>`
}
function runScan(){
 if(scanStep!==0&&scanStep!==2)return
 scanStep=1;render()
 scanTimer=setTimeout(()=>{scanStep=2;render()},1200)
}
function recognize(){
 if(scanStep!==2)return
 scanStep=3;render()
 scanTimer=setTimeout(()=>{
  const fresh=initial().boxes
  if(!data.draft&&JSON.stringify(data.boxes)===JSON.stringify(fresh))go('spark')
  else modal('已完成演示识别',`<p>识别到 12 个题目区域，预选 4 道。你已经修改过这份试卷，可以继续上次的校对，也可以用本次识别结果覆盖草稿。错题本会在你确认之后更新。</p>`,
   btn('restart','重新预选','reset')+btn('go:spark','保留修改并校对','spark','primary'),'small')
 },1300)
}
function book(){
 return `${lead('数学错题',`共 ${data.boxes.length} 道，已确认 ${checked().length} 道${data.draft?' · 校对草稿尚未更新到错题本':''}`,btn('go:spark','圈选修改','scan')+btn('go:quiz','智能组卷','quiz','primary'))}
 <section class="book-tools"><div class="splitrow">${tabs(['全部','待确认','待复习','已掌握','已收藏'],filter,'filter')}${tabs(['批改卷','空白题'],clean?'空白题':'批改卷','view')}</div>
 <div class="row">${searchbar('bookSearch','搜索题号、知识点或题目内容',search)}
 <select id="topic" aria-label="知识点">${opt('全部','全部知识点',topic)+groups().map(([t])=>opt(t,t,topic)).join('')}</select></div></section>
 <div id="books">${bookCards()}</div>`
}
function match(text,q){const norm=t=>t.normalize('NFKC').replaceAll('－','-').replaceAll('−','-').replace(/\s/g,'').toLowerCase();return norm(text).includes(norm(q))}
function bookCards(){
 const list=data.boxes.filter(b=>{
  const m=meta(b)
  return (topic==='全部'||m.topic===topic)&&(filter==='全部'||filter===status(b)||(filter==='已收藏'&&record(b).star))&&match([b.id,m.title,m.keywords,m.topic,m.instruction,record(b).note].join(' '),search)
 })
 if(!list.length)return `<div class="panel">${data.boxes.length?empty('没有匹配的题目','filter:全部','清除筛选'):empty('试卷中暂未选题','go:spark','圈选错题')}</div>`
 return list.map(b=>{
  const m=meta(b)
  return `<article class="panel entry"><div class="splitrow"><div class="row">${tag('数学','purple')}<h3>${m.topic}</h3>${stateTag(b)}</div>
  <button data-do="star:${b.key}" class="star ${record(b).star?'lit':''}" title="${record(b).star?'取消收藏':'收藏'}">${icon('star',20)}</button></div>
  <button class="snippet" data-do="detail:${b.key}" aria-label="查看${m.title}">${crop(b,clean)}</button>
  <div class="entry-foot"><small>${PAPER} · ${m.title}</small><div class="row">${b.ok?btn('detail:'+b.key,'查看详情','','link'):btn('edit:'+b.key,'去确认','spark','link')}${icon('next',14)}</div></div></article>`
 }).join('')
}
function chooseFilter(f,t='全部'){
 search='';topic=t;filter=f;go('book')
}
function detail(key,reset=true){
 const b=get(key),m=meta(b),r=record(b)
 if(reset){detailClean=clean;dialogKey=b.key}
 modal(`${m.topic}　${m.title}`,`<div class="splitrow">${stateTag(b)}${tabs(['批改卷','空白题'],detailClean?'空白题':'批改卷','detailView')}</div>
 <div class="detail-question">${crop(b,detailClean)}</div>
 <div class="block splitrow"><small>题目来源　${NAME} · 第 1 页</small>${findQ(b.id)?btn('editText:'+b.id,'校正题面','quiz','link'):''}</div>
 <details class="answer"><summary>参考答案与解析</summary><h3>${esc(m.answer||'请对照原卷核对')}</h3><p>${esc(m.explain)}</p></details>
 <label class="control"><strong>错因笔记</strong><textarea aria-label="错因笔记" id="note" rows="3" maxlength="300" placeholder="记录孩子的解题思路或易错点，输入自动保存">${esc(r.note)}</textarea></label>`,
 btn('edit:'+key,'重新圈选','scan')+(b.ok?btn('master:'+key,mastery(b)?'移回待复习':'标为已掌握','good','soft')+btn('close','完成','','primary'):btn('edit:'+key,'去校对确认','spark','primary')))
}
function builder(){
 return `${lead('生成练习卷','从已确认的错题中选题，预览空白卷面。',btn('print','打印 / 存为 PDF','printer','primary','id="print"'+(quiz.keys.length?'':' disabled')))}
 <div class="columns quiz-layout"><div>
 <section class="panel">${head('选择题目','toggleAll',quiz.keys.length===checked().length?'清空':'全选')}
 <div class="checklist">${checked().map(b=>`<label><input type="checkbox" data-key="${b.key}" ${quiz.keys.includes(b.key)?'checked':''}><div><strong>${meta(b).topic}</strong><small>${meta(b).title}　${status(b)}</small></div><div class="mini">${crop(b,true)}</div></label>`).join('')||empty('请先在校对页确认选题','go:spark')}</div>
 ${data.boxes.length>checked().length?`<div class="notice">${icon('info',16)}待确认的题目不会加入练习卷。</div>`:''}
 <div class="row block">${btn('smart','优先待复习','spark','soft grow')}${btn('shuffle','打乱顺序','shuffle','grow')}</div>
 </section>
 <section class="panel block">${head('卷面设置')}<label class="control"><span>标题</span><input type="text" id="quizTitle" value="${esc(quiz.title)}" maxlength="28"></label>
 ${formatControls(quiz)}</section>
 </div><section class="panel preview-panel"><div class="splitrow"><h3>打印预览</h3><small id="count"></small></div><div id="preview">${preview()}</div></section></div>`
}
function formatControls(s){
 return `<div class="settings-row">答题留白<select id="space" aria-label="答题留白">${opt(0,'紧凑',s.space)+opt(60,'标准',s.space)+opt(120,'宽松',s.space)}</select></div>`+
 [['showNumber','保留原卷题号'],['answers','附独立答案页']].map(([id,label])=>`<label class="settings-row">${label}<input class="switch" type="checkbox" id="${id}" ${s[id]?'checked':''}></label>`).join('')
}
function preview(){return sheets(quiz.keys.map(get).filter(Boolean),quiz)}
function previewCount(){
 $('#count').textContent=`A4 · ${quiz.keys.length} 道题 · ${$$('#preview .sheet-page').length} 页`
 $('#print').disabled=!quiz.keys.length
 $('[data-do="toggleAll"]').innerHTML=(quiz.keys.length===checked().length?'清空':'全选')+icon('next',14)
}
function refreshQuiz(){
 $('#preview').innerHTML=preview();previewCount()
}
window.addEventListener('beforeprint',()=>{
 if(route==='quiz'&&quiz.keys.length)$('#prints').innerHTML=preview()
})
window.addEventListener('afterprint',()=>{$('#prints').innerHTML=''})


function plan(){
 const list=checked().filter(b=>status(b)===practiceFilter)
 return `${lead('我的复习计划','完成练习后自行核对。还需练习的题会安排在 '+data.days+' 天后再做。',btn('go:settings','复习设置','settings'))}
 <section class="panel practice-banner">
 <div class="row"><span class="tile purple">${icon('date',26)}</span><div><small>${dateLabel(today())} · 今日任务</small><h2>${due().length?`${due().length} 道错题待复习`:'今天的复习已完成'}</h2></div></div>
 <div>${due().length?btn('practice','开始复习','play','primary tall'):checked().length?btn('practice:all','再练一遍','reset','primary'):btn('go:spark','校对试卷','spark','primary')}</div>
 </section>
 <section class="panel">${tabs(['待复习','已安排','已掌握'],practiceFilter,'plan')}
 <div class="block">${list.map(b=>`<div class="plan-row">
 <div class="row"><span class="tile ${mastery(b)?'green':'purple'}">${icon(mastery(b)?'good':'book',20)}</span>
 <div><h4>${meta(b).topic}</h4><small>${meta(b).title} · 已练 ${record(b).count||0} 次</small></div></div>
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
 modal('错题重练',`<div class="splitrow">${tag(m.topic,'purple')}<small>第 ${pos+1} / ${list.length} 题</small></div>
 <div class="bar"><div style="width:${(pos+1)*100/list.length}%"></div></div>
 <h4>${m.instruction}</h4><div class="detail-question">${crop(b,true)}</div>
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
 const n=checked().length,m=mastered().length
 return `${lead('数学学习概况',`二年级上册 · 依据 ${PAPER} 第 1 页及本机练习记录统计`,btn('go:date','复习计划','date','primary'))}
 ${metrics()}<div class="twocol">
 <section class="panel">${head('知识点掌握情况')}
 ${groups().map(([name,total],i)=>{
 const related=checked().filter(b=>meta(b).topic===name)
 const done=related.filter(mastery).length
 return `<button class="knowledge" data-do="topic:${name}"><div class="splitrow"><strong>${name}</strong><small>已掌握 ${done} / ${related.length} 道${total>related.length?' · '+(total-related.length)+' 道待确认':''}</small></div>
 <div class="bar"><div style="background:${colors[i]};width:${done/Math.max(1,related.length)*100}%"></div></div></button>`
 }).join('')||empty('暂无统计记录')}
 <p>已确认 ${n} 道，掌握率 ${Math.round(m/Math.max(1,n)*100)}%。待确认题不计入掌握率。</p></section>
 <section class="panel">${head('错题知识点分布')}${donut()}</section></div>
 <section class="panel">${head('复习建议')}
 <div class="splitrow"><p>${due().length?'可以先练习'+[...new Set(due().map(b=>meta(b).topic))].join('、')+'，并记录易错点。':n?'今天没有待复习的题目，可以查看已安排的练习。':'请先确认错题，再开始复习。'}</p>${due().length?btn('practice','开始复习','play','soft'):btn('go:book','查看错题本','','soft')}</div></section>`
}
function settings(){
 return `${lead('偏好设置','修改后自动保存到当前浏览器。演示数据可随时恢复。')}
 <div class="settings-grid"><section class="panel">${head('学生信息')}
 <div class="row"><span class="avatar">${$('#avatarArt').innerHTML.replaceAll('hair','faceMask')}</span><div><h4 id="shownName">${esc(data.name)}</h4><small>二年级上册 · 数学</small></div></div>
 <label class="control"><span>学生昵称</span><input id="student" maxlength="8" value="${esc(data.name)}" placeholder="输入昵称"></label>
 <div class="settings-row">未掌握的题目<select id="days" aria-label="复习间隔">${[1,2,3,7].map(v=>opt(v,v+' 天后再练',data.days)).join('')}</select></div></section>
 <section class="panel">${head('扫描与识别')}
 <div class="settings-row">扫描设备${btn('device','Epson L4266'+icon('next',15),'','link')}</div>
 <div class="settings-row">本地 OCR<span class="row">${tag('已应用','green')}Apple Vision</span></div>
 <div class="settings-row">偏好模型<select id="provider" aria-label="偏好模型">${['DeepSeek','OpenAI'].map(n=>opt(n,n,data.provider)).join('')}</select></div>
 <p class="helper">此选项仅演示设置。样例使用已有的 DeepSeek 识别结果，切换模型不会重跑或读取密钥。</p></section>
 <section class="panel">${head('组卷默认设置')}${formatControls(data)}<small>下次新建练习卷时生效。</small></section>
 <section class="panel">${head('演示数据')}
 <p>${persistent?'草稿、复习记录和偏好保存在本浏览器。':'当前浏览器限制本地存储。'}样卷已裁去姓名栏，仍包含手写笔迹。请保管好本地文件。</p>
 <div class="settings-row"><span>示例试卷</span><strong>1 份 · 1 页</strong></div>
 ${btn('reset','恢复初始演示','reset','block')}</section></div>`
}
let modalBack=null
function modal(title,body,actions='',cls=''){
 if(!$('#layer').firstChild)modalBack=document.activeElement
 $('#layer').innerHTML=`<div class="shade"><section role="dialog" aria-modal="true" aria-labelledby="mod-title" class="dialog ${cls}"><div class="splitrow modhead"><h3 id="mod-title">${title}</h3>${btn('close','','close','flat','aria-label="关闭"')}</div>
 <div class="modbody">${body}</div>${actions?`<div class="modfoot">${actions}</div>`:''}</section></div>`
 pickers.mount($('#layer'))
 $('.modhead .btn').focus({preventScroll:true})
}
function closeDialog(){
 pickers.close()
 $('#layer').replaceChildren()
 if(modalBack?.isConnected)modalBack.focus({preventScroll:true})
 modalBack=null
 if(route==='scan'&&scanStep===3){clearTimeout(scanTimer);scanStep=2;render()}
}
function showPaper(kind){
 const isClean=kind==='clean'
 modal(PAPER,`<div class="splitrow"><small>二年级数学 · 第 1 页</small>${tabs(['批改卷','空白卷'],isClean?'空白卷':'批改卷','paperView')}</div><div class="full-sheet">${crop(PAGE,isClean)}</div>`,btn('close','返回')+btn(isClean?'editorBlank':'go:spark','进入校对','spark','primary'),'large')
}
function help(){
 modal('使用帮助',`<div class="help-steps">${[
 ['scan','扫描试卷','开始扫描演示，检查原卷后点「识别错题」。这里会回放这张数学卷的识别结果。'],
 ['spark','校对选区','拖动选框或用圈选补题。点选题框后可用「改题面」修正文字和符号。橙色选区需要核对，不要的题先从清单删除。'],
 ['book','整理错题','确认并更新后，当前清单里的题目都会收入错题本。可以收藏、记错因、核对答案。'],
 ['date','让孩子重做','按复习计划看空白题，做完再看解析。选择是否掌握，系统会更新下次复习日期。'],
 ['quiz','打印练习卷','选题后设置答题留白和答案页，点「打印 / 存为 PDF」使用系统打印窗口。']
 ].map(([ic,note,body])=>`<div class="row"><span class="tile purple">${icon(ic,20)}</span><div><h4>${note}</h4><p>${body}</p></div></div>`).join('')}</div>`,btn('go:settings','演示设置')+btn('correct','打开校对页','spark','primary'))
}
function about(){
 modal('本机演示模式',`<p>页面内置了 Epson L4266 的一页实扫数学卷、已校正的空白题面和识别结果。为了方便体验，3 道红叉题已预设为确认，另 1 道留给你判断。“同学”是演示昵称。</p>
 <p class="block">圈选、收藏、笔记、复习及打印都可以操作。扫描与 AI 识别为回放，不会联网或调用设备。${persistent?'你的修改在当前浏览器本地保存。':'当前浏览器不允许保存，下次打开会恢复初始状态。'}</p>`,btn('go:settings','演示设置','settings')+btn('close','知道了','','primary'),'small')
}
function device(){
 modal('Epson L4266',`<div class="row"><span class="tile purple">${icon('printer',26)}</span><div><h4>平板扫描 · 彩色 300 dpi</h4><small>演示设备</small></div></div><p class="block">样卷来自这台一体机的扫描结果。演示期间无需放置纸张，也不会查询设备的在线状态。</p>`,btn('close','关闭')+btn('go:scan','体验扫描','scan','primary'),'small')
}


function action(act){
 const [a,k]=act.split(':')
 switch(a){
  case 'go':if(k==='book'){chooseFilter('全部');return}go(k);break
  case 'correct':go('spark',pending()[0]);break
  case 'edit':go('spark',get(k));break
  case 'editorBlank':go('spark',null,true);break
  case 'menu':
   if(matchMedia('(max-width:780px)').matches)$('#app').classList.toggle('drawer')
   else $('#app').classList.toggle('compact')
   break
  case 'profile':go('settings');$('#student').select();break
  case 'device':device();break
  case 'about':about();break
  case 'help':help();break
  case 'close':closeDialog();break
  case 'teacher':modal('老师的空白试卷',`<p>如果有老师发的同版空白 PDF，可以按版面对应位置提取原题。这个样例没有配套 PDF，空白题通过本地 OCR 和识别结果重新排版，建议对照原卷核对表格和符号。</p>`,btn('paper:clean','查看空白卷','eye','primary'),'small');break
  case 'size':if(scanStep===1||scanStep===3)return;scanSize=k.slice(0,2);scanStep=0;render();break
  case 'startScan':runScan();break
  case 'recognize':recognize();break
  case 'restart':paperDraft(initial().boxes);go('spark');break
  case 'paper':showPaper(k);break
  case 'paperView':showPaper(k==='空白卷'?'clean':'marked');break
  case 'topic':chooseFilter('全部',k);break
  case 'filter':chooseFilter(k);break
  case 'view':clean=k==='空白题';render();break
  case 'detail':detail(k);break
  case 'detailView':detailClean=k==='空白题';detail(dialogKey,false);break
  case 'star':{
   const b=get(k);update(b,{star:!record(b).star})
   $('#books').innerHTML=bookCards()
   toast(record(b).star?'已收藏':'已取消收藏');break
  }
  case 'master':{
   const b=get(k);update(b,{learned:!mastery(b),date:''})
   closeDialog();render();toast(mastery(b)?'已标为掌握':'已移回待复习');break
  }
  case 'toggleAll':quiz.keys=quiz.keys.length===checked().length?[]:checked().map(b=>b.key);render();break
  case 'smart':quiz.keys=(due().length?due():checked()).map(b=>b.key);render();toast(due().length?'已选择今天待复习的题目':'已选择全部确认题');break
  case 'shuffle':{
   const prev=quiz.keys.join()
   if(quiz.keys.length<2){toast('选两道以上的题才能打乱顺序');break}
   for(let i=quiz.keys.length-1;i>0;i--){
    const j=Math.floor(Math.random()*(i+1))
    ;[quiz.keys[i],quiz.keys[j]]=[quiz.keys[j],quiz.keys[i]]
   }
   if(quiz.keys.join()===prev)quiz.keys.push(quiz.keys.shift())
   refreshQuiz();toast('已打乱卷面顺序');break
  }
  case 'print':if(quiz.keys.length){$('#prints').innerHTML=preview();window.print()}break
  case 'practice':practice(k);break
  case 'plan':practiceFilter=k;render();break
  case 'reveal':practiceCard(true);break
  case 'grade':grade(k==='yes');break
  case 'reset':modal('恢复初始演示？','<p>这会清除本 Demo 的选区草稿、题面校正、收藏、笔记、复习记录和设置，恢复到 3 道已确认、1 道待确认。不会更改磁盘上的试卷文件。</p>',btn('close','取消')+btn('restore','确认恢复','','primary'),'small');break
  case 'editText':editText(k);break
  case 'saveText':saveText();break
  case 'resetText':editText(editingId,true);break
  case 'restore':data=initial();quiz=study=null;search='';topic=filter='全部';clean=false;scanSize='A4';save();applyCorrections(document);go('home');toast('已恢复初始演示');break
 }
}
document.addEventListener('click',e=>{
 const el=e.target.closest('[data-do]')
 if(e.target.matches('.shade')){closeDialog();return}
 if($('#app').classList.contains('drawer')&&!e.target.closest('#rail')&&!e.target.closest('[data-do="menu"]')){$('#app').classList.remove('drawer');return}
 if(el&&!el.disabled)action(el.dataset.do)
})
document.addEventListener('input',({target:t})=>{
 if(t.id==='paperSearch')$('#papersList').innerHTML=match(PAPER+' 二年级上册 数学 '+TIME+' '+TIME.replaceAll('-','.'),t.value)?paperCard(true):empty('没有匹配的试卷')
 if(t.id==='bookSearch'){search=t.value;$('#books').innerHTML=bookCards()}
 if(t.id==='note')update(get(dialogKey),{note:t.value})
 if(t.id==='quizTitle'){quiz.title=t.value;refreshQuiz()}
 if(t.id==='student'&&t.value.trim()){
  data.name=t.value.trim();if(quiz)quiz.name=data.name;save()
  $('#shownName').textContent=data.name;topbar()
 }
})
document.addEventListener('change',({target:t})=>{
 if(t.id==='student')t.value=data.name
 if(t.id==='topic'){topic=t.value;$('#books').innerHTML=bookCards()}
 if(t.dataset.key){
  const k=Number(t.dataset.key)
  quiz.keys=t.checked?[...quiz.keys,k]:quiz.keys.filter(id=>id!==k)
  refreshQuiz()
 }
 if(['answers','showNumber','space'].includes(t.id)){
  const v=t.type==='checkbox'?t.checked:Number(t.value)
  if(route==='quiz'){quiz[t.id]=v;refreshQuiz()}else{data[t.id]=v;if(quiz)quiz[t.id]=v;save()}
 }
 if(['days','provider'].includes(t.id)){data[t.id]=t.id==='days'?Number(t.value):t.value;save()}
})
document.addEventListener('keydown',e=>{
 if(e.key==='Escape'){
  if($('.dialog'))closeDialog()
  else $('#app').classList.remove('drawer')
 }
 if(e.key==='Tab'&&$('.dialog')){
  const allowed=$$('.dialog :is(button,input,summary,select,textarea):not(:disabled):not([hidden])')
  if(!allowed.includes(document.activeElement)||(!e.shiftKey&&document.activeElement===allowed.at(-1))||(e.shiftKey&&document.activeElement===allowed[0])){
   e.preventDefault();allowed[e.shiftKey?allowed.length-1:0].focus()
  }
 }
})


let editingId=null
function fields(sheet,id){
 const i=QUESTIONS.findIndex(q=>q.id===id)
 return Array.from(sheet.querySelectorAll(':scope > svg')[i].querySelectorAll('text')).filter(t=>!t.closest('.origNum'))
}
function defaults(id){
 const [,answer,explain]=INFO[id]
 return {lines:fields(baseArt.querySelector('#blankSheet'),id).map(n=>n.textContent),answer,explain}
}
function fillSheet(sheet,id,lines){
 fields(sheet,id).forEach((node,i)=>node.textContent=lines[i])
}
function applyCorrections(doc){
 doc.querySelectorAll('#blankSheet,#unnumbered').forEach(sheet=>{
  for(const {id} of QUESTIONS)fillSheet(sheet,id,(data.corrections[id]||defaults(id)).lines)
 })
}
function editText(id,reset=false){
 const b=findQ(id)
 if(!b)return
 editingId=id
 const shown=!reset&&data.corrections[id]||defaults(id)
 const preview=$('#blankSheet').cloneNode(true)
 preview.id='workSheet'
 fillSheet(preview,id,shown.lines)
 $('#workSheet')?.remove()
 $('#art').append(preview)
 modal('校正题面 · '+b.title,`<div class="fix-pair">
 <div><small>扫描原题</small><div class="fix-figure">${crop(b)}</div></div>
 <div><small>空白题预览</small><div class="fix-figure">${crop(b,true).replace('#blankSheet','#workSheet')}</div></div>
 </div>
 <p class="helper">逐项校对印刷文字和数学符号。保留原有空格和行长，改动数字时请同步修改答案。</p>
 <div class="fix-fields">${shown.lines.map((line,i)=>`<input aria-label="题面第 ${i+1} 项" value="${esc(line)}" maxlength="120" ${line.length>10?'class="line"':''}>`).join('')}</div>
 <label class="control">参考答案<input id="fixAnswer" value="${esc(shown.answer)}" maxlength="70"></label>
 <label class="control">解题思路<textarea id="fixNotes" rows="2" maxlength="90">${esc(shown.explain)}</textarea></label>`,btn('resetText','还原原题','reset','flat')+'<div class="grow"></div>'+btn('close','取消')+btn('saveText','保存校正','tick','primary'),'large fix')
 $('.fix-fields').addEventListener('input',()=>fillSheet(preview,id,$$('.fix-fields input').map(el=>el.value)))
}
function saveText(){
 const id=editingId
 const lines=$$('.fix-fields input').map(el=>el.value)
 if(lines.some(t=>!t.trim()))return toast('请补全空白题面')
 data.corrections[id]={lines,answer:$('#fixAnswer').value.trim(),explain:$('#fixNotes').value.trim()}
 save()
 applyCorrections(document)
 if(route==='spark'){
  const editor=$('#editor').contentDocument
  applyCorrections(editor)
  editor.querySelector('#blank').click()
 }else{
  render()
 }
 closeDialog()
 if(route!=='spark'&&get(dialogKey)?.id===id){
  detailClean=true;detail(dialogKey,false)
 }
 toast('已更新空白题和练习卷')
}
applyCorrections(document)
go('home')
