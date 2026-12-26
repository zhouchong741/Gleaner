
// One origin per running desktop service. The fragment is removed before displaying the page.
const localToken=location.hash.substring(1)||sessionStorage.getItem('service')
if(location.hash){sessionStorage.setItem('service',localToken);history.replaceState(null,'',location.pathname)}
const apiRoot='/'+encodeURIComponent(localToken||'invalid')+'/'
const fileURL=(p,name)=>apiRoot+'file/'+p.id+'/'+name+'?v='+(name==='aligned.png'||name==='pdf.png'?p.teacher?.version:p.body||p.angle)
async function request(path,params,file){
 const options={cache:'no-store'}
 if(params){
  options.method='POST'
  options.headers={'X-Shiti':'1','Content-Type':file?'application/octet-stream':'application/json'}
  if(file)path+='?options='+encodeURIComponent(JSON.stringify(params))
  options.body=file||JSON.stringify(params)
 }
 let res
 try{res=await fetch(apiRoot+path,options)}catch{
  throw Object.assign(Error('无法连接本机拾题服务，请重新打开拾题。'),{disconnected:true})
 }
 if(res.ok&&res.headers.get('Content-Type')==='application/pdf')return res.blob()
 const value=await res.json()
 if(!res.ok)throw Object.assign(Error(value.error||'请求无法完成。'),{status:res.status})
 return value
}
let catalog=[],deletedPapers=[],current=null,rev=0,data,uid=0,busy=false,scanForm,scanPage
let saving=null,dirty=false,saveTimer=null,pendingSave=null
const editIntents=new Set()
let pageIssues=[]
const paperCount=()=>pageIndex().byGroup.size
const pageName=p=>p.title+' · 第 '+p.part+' 页'
const findPage=id=>pageIndex().pages.get(id)
const ready=()=>pageIndex().ready
const pageFor=b=>findPage(b.pid)||current
const get=k=>selections().byKey.get(k)
const checked=()=>data.boxes
const state=p=>data.pages[p.id]
const draft=p=>state(p).draft??state(p).boxes
const pending=()=>ready().flatMap(p=>draft(p).filter(b=>!b.ok))
const hasDraft=()=>ready().some(p=>state(p).draft!=null)
const findQ=(id,pid)=>pageIndex().questions.get(pid??current?.id)?.get(id)
// A linked page defaults to its original, including attachments from older libraries.
// A manual AI choice applies only to that particular version of the attachment.
const selectedTeacher=p=>!!p.teacher&&state(p)?.aiVersion!==p.teacher.version
// A manual rectangle retains the ID of the question used to start it. A
// larger rectangle can also contain other parts of that same exercise.
// Both the saved box and page.questions use 900-unit page coordinates.
function selectedParts(page,box){
 if(box.kind!=='manual'||box.poly||!box.id||/^0-0-/.test(box.id))return []
 const family=box.id.match(/^(.+)-\d+$/)?.[1]
 if(!family)return []
 const parts=page.questions.filter(q=>
  q.id.match(/^(.+)-\d+$/)?.[1]===family&&
  q.x>=box.x-1&&q.y>=box.y-1&&q.x+q.w<=box.x+box.w+1&&q.y+q.h<=box.y+box.h+1)
 return parts.length>1&&parts.some(q=>q.id===box.id)?parts:[]
}
function partLabel(q){
 return '('+q.id.split('-').at(-1)+')'
}
function partTitle(parts){
 const id=parts[0].id.replace(/-\d+$/,'')
 return '第 '+id+' 题 · '+parts.length+' 小问'
}
function meta(b){
 const p=pageFor(b),q=findQ(b.id,p.id)
 const fix=data.corrections[p.id+':'+b.id]
 const f=q||{title:b.poly?'自由选区':'矩形选区',topic:'人工圈选'}
 const parts=selectedParts(p,b)
 if(parts.length){
  const collect=field=>parts.map(part=>{
   const edit=data.corrections[p.id+':'+part.id]
   const value=edit?.[field]??part[field]
   return value?partLabel(part)+' '+value:''
  }).filter(Boolean).join('　')
  return {...f,title:esc(partTitle(parts)),answer:collect('answer'),explain:collect('explain'),
   keywords:parts.map(part=>[part.keywords,...(data.corrections[p.id+':'+part.id]?.lines||[])].join(' ')).join(' '),
   instruction:parts[0].instruction||'请完成下列题目。'}
 }
 return {...f,answer:fix?.answer??q?.answer??'',explain:fix?.explain??q?.explain??'',
  keywords:(q?.keywords||'')+' '+(fix?.lines?.join(' ')||''),instruction:q?.instruction||'请完成下列题目。'}
}
function initialPage(p){
 const draft=p.questions.filter(q=>q.status!=='none').map(({id,x,y,w,h,status},i)=>({id,x,y,w,h,key:i+1,kind:status==='cross'?'ai':'uncertain',ok:false}))
 return {boxes:[],draft,teacher:null}
}
async function reloadLibrary(){
 const known=Object.fromEntries(catalog.map(p=>[p.id,p.pageVersion]))
 loadLibrary(await request('library',{known}))
}
function loadLibrary(payload){
 const old=new Map(catalog.map(p=>[p.id,p]))
 const prior=data
 catalog=payload.library.map(p=>p.unchanged?old.get(p.id):p)
 pageIssues=payload.issues||[]
 unfinishedScans=payload.unfinished||[]
 deletedPapers=payload.deleted||[]
 rev=payload.rev
 data={name:'同学',space:0,answers:false,showNumber:false,days:2,notes:{},corrections:{},pages:{},...payload.data}
 if(!data.spaceChosen&&data.space===60)data.space=0
 for(const p of ready()){
  if(!state(p)||state(p).preparing)data.pages[p.id]={...initialPage(p),teacher:state(p)?.teacher||null,aiVersion:state(p)?.aiVersion}
  const previous=old.get(p.id)?.body===p.body?prior?.pages[p.id]:null
  upgradeSelections(p.id,state(p),data.notes,previous)
  upgradePrintReviews(p,state(p))
  p.questions.forEach(q=>q.pid=p.id)
 }
 Object.defineProperty(data,'boxes',{get:()=>selections().boxes})
 current=findPage(current?.id)||ready().find(p=>state(p).draft)||catalog[0]||null
 if(!$('#art'))$('#defs').innerHTML='<defs id="art"></defs>'
 const keep=new Set(catalog)
 for(const p of old.values()){
  if(keep.has(p))continue
  for(const prefix of ['markedSheet','teacherSheet','blankSheet','unnumbered'])document.getElementById(prefix+p.id)?.remove()
  printMatches.delete(p.id)
 }
 if(prior&&JSON.stringify(prior.corrections)!==JSON.stringify(data.corrections))applyCorrections(document)
}

// Do not add hundreds of <image> elements to hidden defs. WebKit can fetch
// them even when no visible thumbnail or printed page references the layer.
function mountImage(p,teacher){
 const id=(teacher?'teacherSheet':'markedSheet')+p.id
 if(document.getElementById(id))return
 const file=teacher?'aligned.png':'preview.jpg'
 $('#art').insertAdjacentHTML('beforeend',`<g id="${id}"><image width="900" height="${p.height}" href="${fileURL(p,file)}"/></g>`)
}
function mountBlank(p,html){
 const art=$('#art')
 art.insertAdjacentHTML('beforeend',html.replace('id="blankSheet"',`id="blankSheet${p.id}"`))
 const blank=document.getElementById('blankSheet'+p.id)
 p.original=blank.cloneNode(true)
 const clean=blank.cloneNode(false)
 clean.id='unnumbered'+p.id
 art.append(clean)
 applyPageText(document,p)
}
const layerRequests=new WeakMap()
function prepareLayers(pages){
 const pending=new Set(),needed=[]
 for(const p of new Set(pages)){
  if(!p?.questions||p.original)continue
  if(layerRequests.has(p))pending.add(layerRequests.get(p))
  else needed.push(p)
 }
 // A single action can select many pages. Limit each reply and load batches
 // in order. If the catalog changes in flight, discard obsolete drawings.
 let previous=Promise.resolve()
 for(let i=0;i<needed.length;i+=16){
  const batch=needed.slice(i,i+16)
  const job=previous.then(async()=>{
   const layers=await request('layers',{pages:batch.map(({id,pageVersion})=>({id,pageVersion}))})
   for(const p of batch){
    if(findPage(p.id)!==p)throw Error('试卷已更新，请重新打开。')
    mountBlank(p,layers[p.id])
   }
  }).finally(()=>{for(const p of batch)layerRequests.delete(p)})
  for(const p of batch)layerRequests.set(p,job)
  pending.add(job)
  previous=job
 }
 return pending.size?Promise.all(pending):null
}
function defaults(id){
 const q=findQ(id)
 return {lines:fields(current.original,id).map(n=>n.textContent),answer:q.answer,explain:q.explain}
}
function applyCorrections(doc){
 for(const p of doc===document?ready():[current])applyPageText(doc,p)
}
function crop(b,clean=false,hide=false,target=null){
 const p=pageFor(b)
 if(clean&&!target&&!b.printLayer&&selectedTeacher(p)&&!selectedParts(p,b).length){
  const match=autoItem(autoReport(p),asLocal(b))
  if(match?.matched)b=match
 }
 if(clean&&!target&&!b.printLayer&&!selectedTeacher(p))prepareTypography(p)
 const id='clip'+ ++uid
 const shape=b.poly?`<polygon points="${b.poly.map(([u,v])=>[b.x+b.w*u,b.y+b.h*v].join(',')).join(' ')}"/>`:`<rect x="${b.x}" y="${b.y}" width="${b.w}" height="${b.h}"/>`
 const layer=target||(clean&&b.printLayer)||(!clean?'markedSheet':selectedTeacher(p)?'teacherSheet':hide?'unnumbered':'blankSheet')+p.id
 if(layer==='markedSheet'+p.id||layer==='teacherSheet'+p.id)mountImage(p,layer.startsWith('teacher'))
 else if(!p.original&&(layer==='blankSheet'+p.id||layer==='unnumbered'+p.id)){
  prepareLayers([p])?.catch(e=>{if(findPage(p.id)===p)toast(e.message)})
 }
 return `<svg aria-hidden="true" class="sheet-img" viewBox="${[b.x,b.y,b.w,b.h].join(' ')}"><defs><clipPath id="${id}">${shape}</clipPath></defs><use href="#${layer}" clip-path="url(#${id})"/></svg>`
}
function entire(p,clean=false){return crop({pid:p.id,x:0,y:0,w:900,h:p.height},clean)}
function showError(err){
 if(err.saving){
  const action=err.status===409?btn('keepEdits','留存副本并重新载入','','primary'):btn('retrySave','重试保存','','primary')
  return modal('有更改尚未保存',`<p>${esc(err.message)}</p>`+(err.status===409?
   '<p class="helper">可将本窗口的编辑另存到资料库内的「未同步编辑」文件夹，再载入磁盘版本。副本用于手动核对，不会覆盖或自动合并。</p>':''),
   btn('close','返回检查')+action,'small task-error')
 }
 const retry=err.checkProgress&&savedTask()
 modal(retry?'暂时无法获取进度':'暂时无法完成',`<p>${esc(err.message||String(err))}</p>`,
  retry?btn('close','关闭')+btn('checkProgress','重新查看进度','','primary'):btn('close','知道了','','primary'),'small task-error')
}
function save(intent){
 if(intent)editIntents.add(intent)
 dirty=true
 clearTimeout(saveTimer)
 saveTimer=setTimeout(()=>flush().catch(showError),140)
}
async function sendSave(){
 // Preserve the exact pre-edit snapshot across a lost response. A subsequent
 // keystroke must get its own revision after this one is acknowledged.
 if(!pendingSave){
  pendingSave={operationId:newStudyId(),rev,data:clone(data),edits:[...editIntents]}
  editIntents.clear()
 }
 const packet=pendingSave
 try{
  let result
  try{result=await request('save',packet)}
  catch(e){
   if(!e.disconnected&&!(e instanceof SyntaxError))throw e
   result=await request('save',packet)
  }
  if(result.rev!==packet.rev+1)throw Error('未收到有效的保存回执，请重试。')
  rev=result.rev
  pendingSave=null
  if(JSON.stringify(packet.data)!==JSON.stringify(data))dirty=true
 }catch(e){
  // A connection failure or an incomplete response does not tell us whether
  // the atomic rename happened. Replay this packet before any newer edits.
  if(e.status>=400&&e.status<500){
   for(const intent of packet.edits)editIntents.add(intent)
   pendingSave=null
  }
  else e.message='尚未确认保存结果。已保留本窗口的编辑，重试时会先核对上次保存。'
  dirty=true
  throw Object.assign(e,{saving:true})
 }
}
async function flush(){
 clearTimeout(saveTimer)
 while(dirty||saving){
  if(saving){await saving;continue}
  dirty=false
  saving=sendSave().finally(()=>{saving=null})
  await saving
 }
}
async function keepEdits(){
 if(!dirty||saving||busy)return
 busy=true
 clearTimeout(saveTimer)
 const app=$('#app')
 app.inert=true
 try{
  const copy=await request('preserveEdits',{rev,data})
  await reloadLibrary()
  pendingSave=null;dirty=false;editIntents.clear()
  quiz=study=null
  refreshPaperViews()
  go('home')
  modal('已保留本地编辑',`<p>当前显示磁盘版本。本地副本请在以下位置核对。</p><p class="helper">${esc(copy.path)}</p>`,
   btn('close','关闭')+btn('storageReveal','打开资料目录','','primary'))
 }finally{busy=false;app.inert=false}
}
window.addEventListener('beforeunload',e=>{
 if(dirty||saving){e.preventDefault();e.returnValue=''}
})
function openEditor(id,first=false){
 const page=findPage(id)||ready()[0]||catalog[0]
 if(!page)return go('scan')
 current=page
 if(!page.questions)return resumePage(page)
 const next=first&&draft(page).find(b=>!b.ok)
 go('spark',next?{...next,revealOnly:!!page.teacher}:null)
}
async function mountEditor(frame,id){
 let r
 try{[r]=await Promise.all([request('editor/'+id),prepareLayers([current]),prepareTypography(current)])}
 catch(error){if(frame.isConnected&&current?.id===id)throw error;return}
 if(!frame.isConnected||current?.id!==id)return
 frame.srcdoc=r.html
 // A previous retry may have succeeded and cached its result on this Mac.
 const page=current
 if(page.teacher&&(page.hasMatchFailure||failedMatch(page))){
  try{await prepareSources([page])}
  catch{ /* The retry action checks the local cache again before approval. */ }
  if(frame.isConnected&&page===current)refreshProofRetry(page)
 }
}
function paperStart(){
 return {nextReview:examReview(examPages(current)).some(q=>q.id!==current.id),hasSavedBoxes:!!state(current).boxes.length,
  boxes:clone(draft(current)),title:pageName(current),focus:focus?.id??null,focusKey:focus?.localKey??focus?.key??null,
  revealOnly:!!focus?.revealOnly,blank,teacher:selectedTeacher(current),compare:compareRequested(current),
  checkAlignment:current.teacher?.reliable===false}
}
function paperSource(useTeacher){
 if(!current?.teacher)return
 const st=state(current)
 st.teacher=useTeacher?current.teacher.version:null
 if(useTeacher)delete st.aiVersion
 else st.aiVersion=current.teacher.version
 refreshProofActions()
 save()
}
function paperDraft(bs){
 const st=state(current)
 identifySelections(bs,draft(current))
 st.draft=JSON.stringify(bs)===JSON.stringify(st.boxes)?null:clone(bs)
 save();nav();refreshProofActions()
}
async function paperCommit(bs,partial=false){
 if(busy||route!=='spark')return
 const p=current,st=state(p),frame=$('#editor')
 identifySelections(bs,draft(p))
 const accepted=partial?bs.filter(b=>b.ok):bs
 busy=true
 frame.inert=true
 try{
  if(partial||st.draft!=null||JSON.stringify(accepted)!==JSON.stringify(st.boxes)){
   Object.assign(st,{boxes:clone(accepted),draft:partial?clone(bs):null})
   invalidateSelections()
   save('boxes/'+p.id)
  }
  await flush()
 }catch(e){
  // Keep the intended commit in memory. Restoring the previous boxes here
  // would turn them into a second edit after a lost receipt was recovered.
  quiz=study=null
  nav()
  refreshProofActions()
  return showError(e)
 }finally{
  frame.inert=false
  busy=false
 }
 if(route!=='spark'||current!==p||!frame.isConnected)return
 quiz=study=null
 const pages=examPages(p)
 const rest=examReview(pages).filter(q=>q!==p)
 const next=rest.find(q=>q.part>p.part)||rest[0]
 if(next&&!partial)openEditor(next.id,true)
 else if(partial)go('papers')
 else{
  // Keep the current zoom and selection. Only the top actions open output.
  nav()
  refreshProofActions()
 }
 toast(accepted.length?`本页 ${accepted.length} 道已收录到错题本，共 ${data.boxes.length} 道`:'本页校对完成，无错题')
 return !partial&&!next
}
function singlePaperBadges(p){
 const n=p.questions?draft(p).filter(b=>!b.ok).length:0
 const todo=!p.questions||state(p).draft!=null
 const badge=!p.questions?(p.body?'待识别':'待裁切'):n?n+' 道待确认':todo?'待校对':'已校对'
 return tag(badge,todo?'orange':'green')
}
function recentPaperActions(pages){
 const again=btn('again:'+pages[0].id,'续扫一页','plus')
 const compare=matchButton(pages)
 return compare?moreActions(again+compare):again
}
function paperCard(p=catalog[0]){
 if(!p)return empty('还没有试卷。先扫描或导入一页试卷。','go:scan','扫描试卷')
 const pages=examPages(p)
 if(pages.length>1){
  const first=pages[0],waiting=examPending(pages).length
  return `<article class="paper-card">
   <button class="paper-cover" data-do="openPage:${first.id}" title="打开第 ${first.part} 页">${examThumb(first)}</button>
   <div class="paper-meta"><div class="row tags">${tag(first.subject,'purple')}${waiting?tag(waiting+' 页待识别','orange'):tag(examReview(pages).length?'待校对':'已校对','green')}</div>
   <h3>${esc(first.title)}</h3><p>${first.date.replaceAll('-','.')} · 共 ${pages.length} 页 · 已收录 ${examCount(pages)} 道</p>
   <div class="row paper-btns">${!waiting&&!examReview(pages).length&&examCount(pages)?
     btn('previewExam:'+first.id,'预览练习卷','printer','soft'):waiting?btn('exam:'+first.id,'处理整卷','papers','soft'):
     btn('openPage:'+(examReview(pages)[0]||first).id,'校对错题','pencil','soft')}
     ${recentPaperActions(pages)}</div></div></article>`
 }
 const processed=!!p.questions
 const st=state(p)
 const todo=!processed||st.draft!=null
 const image=p.body?'preview.jpg':'original.jpg'
 return `<article data-exam="${p.id}" class="paper-card">
 <button class="paper-cover" data-do="openPage:${p.id}" title="打开第 ${p.part} 页"><img alt="卷面" src="${fileURL(p,image)}" loading="lazy"></button>
 <div class="paper-meta"><div class="row tags">${tag(p.subject,'purple')}${singlePaperBadges(p)}</div>
 <h3>${esc(p.title)}</h3><p>${p.date.replaceAll('-','.')}<span class="sep">·</span>${p.size==='A4'?'A4':'A3 对折'} 第 ${p.part} 页</p>
 <div class="row paper-btns">${
    (!todo&&st.boxes.length?btn('previewExam:'+p.id,'预览练习卷','printer','soft'):btn('correct:'+p.id,processed?'继续校对':'继续处理',processed?'pencil':'scan','soft'))+
    recentPaperActions(pages)}</div></div>
 </article>`
}
function askRemovePaper(id){
 const page=findPage(id)
 if(!page||route!=='papers')return
 const pages=catalog.filter(p=>p.group===page.group)
 const count=pages.reduce((sum,p)=>sum+(state(p)?.boxes?.length||0),0)
 const pendingCount=pages.reduce((sum,p)=>sum+(state(p)?.draft?.filter(b=>!b.ok).length||0),0)
 modal('确认删除整份试卷？',`<div class="trash-summary">
 <span class="tile">${icon('trash',22)}</span><div><h4>${esc(page.title)}</h4>
 <small>${esc(page.subject)} · ${esc(page.date)} · 共 ${pages.length} 页</small></div></div>
 <p>删除后，<b>全部 ${pages.length} 页</b>和<b>${count} 道已收录错题</b>${pendingCount?'、'+pendingCount+' 道待核对题目':''}将从日常列表和统计中隐藏。</p>
 <p class="helper">扫描原件、附件、笔记、收藏和复习记录都会保留，不会自动清理。可随时在「试卷管理」的「历史已删除」中恢复整卷。</p>`,
 btn('close','取消','','','id="keepPaper"')+btn('confirmRemovePaper:'+id,'确认删除','trash','trash-confirm','id="confirmRemovePaper"'),'small trash-dialog')
 $('#keepPaper').focus({preventScroll:true})
}
function showDeletedPapers(){
 if(busy||route!=='papers')return
 const rows=deletedPapers.map(p=>{
  const date=new Date(p.deletedAt)
  const time=Number.isFinite(date.getTime())?today(date)+' '+pad(date.getHours())+':'+pad(date.getMinutes()):'未知'
  return `<article class="deleted-paper"><div>
   <h4>${esc(p.title)}</h4>
   <p>${esc(p.subject)} · ${esc(p.date)} · 共 ${esc(p.count)} 页 · ${esc(p.wrong)} 道错题</p>
   <small>删除时间　${time}</small></div>
   ${btn('restorePaper:'+p.group,'恢复整卷','reset','soft','aria-label="恢复整卷「'+esc(p.title)+'」"')}</article>`
 }).join('')
 modal('历史已删除',rows?`<p class="helper">共 ${deletedPapers.length} 份试卷，不会自动清理。恢复整卷时，原件、附件、错题和复习记录会一起恢复。</p>${rows}`:empty('暂无已删除的试卷'),'','deleted-dialog')
}
function refreshPaperViews(){
 const pages=new Set(catalog.map(p=>p.id)),groups=new Set(catalog.map(p=>p.group))
 if((scanForm?.group&&!groups.has(scanForm.group))||(scanPage&&!pages.has(scanPage.id)))newScan()
 if(quiz)quiz.keys=quiz.keys.filter(k=>get(k))
 quizRows=[];quizPlan=null;study=null;dialogKey=null
 // In-flight comparisons reference the old page objects even if the IDs still match.
 for(const [id,entry] of printMatches)if(!pages.has(id)||entry.pending)printMatches.delete(id)
 if(quiz)for(const key of quizChoices().keys())if(!pages.has(JSON.parse(key)[0]))quizChoices().delete(key)
 for(const cache of [compareChoices,originalRuns,expandedExams]){
  for(const group of cache.keys())if(!groups.has(group))cache.delete(group)
 }
 syncExamExpansion()
}
async function changePaperVisibility(action,key){
 if(busy||route!=='papers')return
 const restore=action==='restorePaper'
 const button=restore?$$('.deleted-dialog .deleted-paper .btn').find(b=>b.dataset.do===action+':'+key):$('#confirmRemovePaper')
 const group=restore?deletedPapers.find(p=>p.group===key)?.group:findPage(key)?.group
 if(!group||button?.dataset.do!==action+':'+key)return
 const ids=catalog.filter(p=>p.group===group).map(p=>p.id)
 const query=$('#paperSearch')?.value||''
 busy=true
 button.disabled=true
 try{
  await flush()
  if(!button.isConnected)return
  closeDialog()
  progress(restore?'正在恢复整份试卷…':'正在将试卷移入「历史已删除」…')
  let conflict
  try{
   if(restore)await request('restorePaper',{group,rev})
   else await request('deletePaper',{id:key,ids,confirm:group,rev})
  }catch(e){
   // Refresh a stale list after a conflict, but never replay the user's choice.
   if(e.status!==409)throw e
   conflict=e
  }
  await reloadLibrary()
  refreshPaperViews()
  const restored=restore&&!conflict&&catalog.find(p=>p.group===group)
  if(restored)expandedExams.add(group)
  go('papers')
  if(!restored&&query&&catalog.length){
   $('#paperSearch').value=query
   $('#papersList').innerHTML=paperList(query)
  }
  if(conflict)throw conflict
  if(restore!==catalog.some(p=>p.group===group))throw Error('试卷状态已更改，已重新载入试卷列表，请核对后再操作。')
  if(restored){
   const card=document.getElementById('pages-'+examPages(restored)[0].id)?.closest('.exam-card')
   requestAnimationFrame(()=>{
    if(!card?.isConnected||busy||$('.dialog'))return
    card.querySelector('.exam-toggle').focus({preventScroll:true})
    card.scrollIntoView({block:'start'})
   })
  }
  toast(restore?'已恢复整份试卷':'整份试卷已移入「历史已删除」')
 }finally{
  finishProgress()
  busy=false
 }
}
function paperList(q=''){
 syncExamExpansion()
 return examGroups().filter(pages=>pages.some(p=>match([pageName(p),p.subject,p.date,p.date.replaceAll('-','.'),p.source].join(' '),q))).map(examCard).join('')||empty(catalog.length?'暂无匹配的试卷':'还没有试卷','go:scan','扫描试卷')
}
function pageWarning(){
 const warning=pageIssues.length?`<div class="notice" role="status"><span>有 ${pageIssues.length} 页资料异常，暂未列入试卷和统计。已保留原记录。</span>${btn('pageIssues','查看详情','info','link')}</div>`:''
 return warning+scanNotice()
}
function showPageIssues(){
 const rows=pageIssues.map(p=>`<article class="deleted-paper"><div><h4>${esc(p.title)}</h4>
 <small>${p.repair?'可尝试从本机识别记录重建，不请求 AI。':'请从独立备份核对原件及页面记录。'}</small></div>
 ${p.repair?btn('repairPage:'+p.id,'本机重建','reset','soft'):''}</article>`).join('')
 modal('资料异常',rows+'<p class="helper">重建前会保留旧校对文件。若本机资料不足，请在「备份与恢复」中将备份恢复到独立目录后核对。</p>',btn('close','关闭'),'deleted-dialog')
}
function papers(){
 if(inExam()){
  const pages=examPages(findPage(focus.page))
  if(pages.length)return examWorkspace(pages)
 }
 return `${lead('我的试卷',`共 ${paperCount()} 份试卷，${catalog.length} 页。点卷名展开或收起，点缩略图直接处理该页。`,btn('deletedPapers','历史已删除','clock')+btn('go:scan','扫描试卷','plus','primary'))}
 ${pageWarning()}<section class="panel">${searchbar('paperSearch','搜索试卷名、学科或日期')}<div id="papersList" class="block">${paperList()}</div></section>`
}
function showPaper(kind){
 const p=current,isClean=kind==='clean'
 modal(esc(pageName(p)),`<div class="splitrow"><small>${p.subject} · ${p.size} · ${p.date}</small>${p.questions?tabs(['批改卷','空白卷'],isClean?'空白卷':'批改卷','paperView'):''}</div>
 <div class="full-sheet">${p.questions?entire(p,isClean):`<img src="${fileURL(p,p.body?'preview.jpg':'original.jpg')}" alt="本机扫描预览">`}</div>`,
 btn('close','返回')+btn(isClean?'editorBlank':'correct:'+p.id,p.questions?'校对错题':'继续处理',p.questions?'pencil':'scan','primary'),'large')
}


function storageLocation(){
 if(!nativeKeychain)return ''
 return `<div class="notice storage-location">${icon('folder')}<span data-storage-path>${esc(storagePath||'正在读取资料位置…')}</span></div>`
}
function storageSettings(){
 modal('资料存储位置',`<h4>当前目录</h4>${storageLocation()}
 <div class="settings-row"><span>在 Finder 中查看</span>${btn('storageReveal','打开目录','folder','link')}</div>
 <div class="settings-row"><span>复制当前资料到新位置</span>${btn('storageCopy','复制并切换','','link')}</div>
 <div class="settings-row"><span>打开已有的拾题目录</span>${btn('storageSwitch','切换资料库','','link')}</div>
 <p class="helper">复制时会在所选位置新建 data 文件夹，保留原目录。切换后，两份资料各自独立。请确认备份包含新位置。</p>`,btn('close','完成','','primary'),'small')
}
function about(){
 modal('拾题 · 本机运行',`<p>试卷、错题本和复习记录保存在这台 Mac 上。确认识别后，拾题将扫描正文和学科发送给 DeepSeek。已关联原版的页面会自动逐题匹配，另发送原版正文图、已识别的题面文字和选框位置。识别与匹配均按用量计费。${nativeKeychain?'可在「系统设置」管理钥匙串中的 API Key，也可以在识别时临时输入。':'密钥在系统输入框中临时使用。'}</p>
 ${storageLocation()}
 <p class="block">关闭窗口后点程序坞的「拾题」图标即可回来。按 ⌘Q 保存并退出。</p>`,btn('quit','退出拾题')+btn('close','知道了','','primary'),'small')
}
// Discovery is independent of paper edits. Never switch away from a saved
// endpoint just because the same model appeared on a different transport.
let scannerList=null,scannerSearch=null,scannerError='',scannerLastSearch=0
const scannerSearchCacheMs=30000
let scannerTest=null,scannerResult=null,scannerFailureTimer=null
let scannerAuto=null,scanInProgress=false
const scannerChanges=new Map()
const connectionName=d=>({usb:'USB',network:'局域网',local:'本机'})[d.transport]
function selectedScanner(){
 if(!scannerList)return null
 if(data.scanner)return scannerList.find(d=>d.id===data.scanner.id)||null
 if(scannerList.length===1)return scannerList[0]
 const legacy=scannerList.filter(d=>d.transport==='usb'&&/epson.*L426/i.test(d.name))
 return legacy.length===1?legacy[0]:null
}
function currentScannerResult(selected){
 return selected && scannerResult?.id===selected.id ? scannerResult:null
}
// One attempt per attachment. A failure does not arm another attempt, even
// when the red indicator expires or the discovery cache is refreshed.
function startScannerMonitoring(){
 if(scannerAuto)return
 scannerAuto={id:data.scanner?.id,pending:!scannerTest&&!scannerResult}
 if(!scanInProgress&&!scannerList)refreshScanners()
 else checkScannerArrival()
}
function checkScannerArrival(){
 if(!scannerAuto?.pending||scannerSearch||scannerTest||scanInProgress)return
 const d=selectedScanner()
 if(!d||scannerAuto.id&&scannerAuto.id!==d.id)return
 testScanner()
}
function scannerClaimed(d){
 if(scannerAuto)scannerAuto={id:d.id,pending:false}
}
function scannerRemoved(id){
 if(scannerResult?.id===id)scannerResult=null
 if(scannerAuto?.id===id)scannerAuto.pending=true
}
function recordScannerResult(d,ok,message){
 // Ignore a late reply for a removed endpoint, even if it has since reappeared.
 if(selectedScanner()!==d)return
 clearTimeout(scannerFailureTimer)
 scannerResult={id:d.id,ok,message}
 // Only transient errors time out. Discovery has its own cache lifetime.
 if(!ok)scannerFailureTimer=setTimeout(()=>{
  scannerResult=null
  updateScanners()
 },30000)
}
function scannerLabel(){
 const selected=selectedScanner(),d=selected||data.scanner
 const name=d?.name||'扫描设备'
 if(scannerSearch)return {name,note:'正在搜索…',state:'pending'}
 if(scannerError)return {name,note:'搜索失败 · 重试',state:'error'}
 if(d){
  const label=(note,state)=>({name,note:connectionName(d)+' · '+note,state})
  if(!selected)return label(scannerList?'未找到':'未搜索','idle')
  if(scannerTest)return label('检测中…','pending')
  const result=currentScannerResult(selected)
  if(result)return result.ok?label('连接成功','connected'):label('连接失败','error')
  return label('未检测','available')
 }
 if(!scannerList)return {name,note:'USB / 局域网',state:'idle'}
 return scannerList.length?{name:'选择扫描仪',note:'发现 '+scannerList.length+' 台',state:'available'}:
  {name:'未找到扫描仪',note:'点击重新搜索',state:'idle'}
}
function syncScannerBadge(){
 const button=$('#rail .device')
 if(!button)return
 const {name,note,state}=scannerLabel()
 button.querySelector('[data-scanner-name]').textContent=name
 button.querySelector('[data-scanner-status]').textContent=note
 button.querySelector('i').dataset.state=state
 button.title='扫描设备 · '+name+' · '+note
 button.setAttribute('aria-label',button.title)
}
function scannerCard(page){
 const {name,note}=scannerLabel()
 const detail=page?[pageName(page),page.transport&&connectionName(page),page.dpi&&page.dpi+' dpi'].filter(Boolean).join(' · '):note
 return icon('printer',23)+'<div><h4>'+esc(page?.source||name)+'</h4><small>'+esc(detail)+'</small></div>'+icon('next',17)
}
function updateScanners(){
 syncScannerBadge()
 const settings=$('.settings-row [data-scanner-name]')
 if(settings)settings.textContent=scannerLabel().name
 const card=$('#scanDevice')
 if(card&&!scanPage)card.innerHTML=scannerCard()
 const list=$('#scannerList')
 if(!list)return
 const selected=selectedScanner()
 const waiting=!!(scannerSearch||scannerTest)
 const missing=data.scanner&&!selected
 const result=currentScannerResult(selected)
 const focused=list.contains(document.activeElement)?document.activeElement.dataset.do:null
 list.innerHTML=scannerSearch?'<p>正在搜索 USB 和局域网扫描仪…</p>':
  scannerError?'<p>'+esc(scannerError)+'</p>':
  (missing?'<p class="missing">未找到上次选择的 '+esc(data.scanner.name)+'（'+connectionName(data.scanner)+'）。请检查连接或选择其他设备。</p>':'')+
  (scannerList?.map(d=>{
   const active=d.id===selected?.id
   const same=scannerList.some(o=>o!==d&&o.name===d.name&&o.transport===d.transport)
   const detail=connectionName(d)+(same?' · 编号 '+d.id.slice(0,6):'')
   return `<button class="choice" data-do="chooseScanner:${d.id}" aria-pressed="${active}" ${waiting?'disabled':''}>
    ${icon('printer',22)}<div><h4>${esc(d.name)}</h4><small>${detail}</small></div>
    ${active?icon('tick',19):''}</button>`
  }).join('')||(!missing?'<p>未找到扫描仪。请检查 USB 连接，或确认设备与 Mac 在同一局域网。</p>':''))+
  (scannerTest?'<p>正在检测平板和彩色扫描参数…</p>':result?'<p class="test-result">'+esc(result.message)+'</p>':
    selected?'<p>已选择 '+esc(selected.name)+'（'+connectionName(selected)+'）</p>':
    scannerList?.length?'<p>请选择要使用的扫描仪。</p>':'')
 $('#refreshScanners').disabled=waiting
 $('#testScanner').disabled=waiting||!selected
 if(focused)Array.from(list.querySelectorAll('button')).find(n=>n.dataset.do===focused)?.focus({preventScroll:true})
}
function refreshScanners(force=false){
 if(scannerSearch)return scannerSearch
 if(scannerTest)return scannerTest
 if(!force&&scannerList?.length&&Date.now()-scannerLastSearch<scannerSearchCacheMs)return
 scannerError=''
 clearTimeout(scannerFailureTimer)
 if(!scannerResult?.ok)scannerResult=null
 scannerSearch=request('scanners',{preferred:data.scanner?.id}).then(items=>{
  scannerList=items
  scannerLastSearch=Date.now()
 }).catch(error=>{
  scannerList=null
  scannerError=error.message
 }).finally(()=>{
  // A native unplug/replug can overtake the worker's older snapshot.
  for(const [id,item] of scannerChanges)applyScannerChange(id,item)
  scannerChanges.clear()
  if(scannerAuto?.id&&scannerList&&!scannerList.some(d=>d.id===scannerAuto.id))scannerRemoved(scannerAuto.id)
  if(scannerResult?.id!==selectedScanner()?.id)scannerResult=null
  scannerSearch=null
  desktopSend('watchScanners')
  updateScanners()
  checkScannerArrival()
 })
 updateScanners()
 return scannerSearch
}
// macOS reports changes without opening a scan session. A reconnection is
// a new discovery, never evidence that a previous check still applies.
function applyScannerChange(id,item){
 if(item){
  if(scannerList?.some(d=>d.id===id))return
  scannerError=''
  scannerList??=[]
  const name=item.name.replace(/[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]/g,' ').trim()
  scannerList.push({...item,name:name||'扫描仪'})
 }else if(scannerList)scannerList=scannerList.filter(d=>d.id!==id)
}
window.shitiScannerChanged=(item,present)=>{
 if(!present)scannerRemoved(item.id)
 if(scannerSearch){
  scannerChanges.set(item.id,present?item:null)
  return
 }
 applyScannerChange(item.id,present?item:null)
 if(scannerResult?.id!==selectedScanner()?.id)scannerResult=null
 updateScanners()
 checkScannerArrival()
}
function device(refresh=true){
 const onForm=route==='scan'&&!scanPage
 modal('扫描设备',`<div class="splitrow"><h4>可用设备</h4>${btn('refreshScanners','刷新','reset','link','id="refreshScanners"')}</div>
  <div id="scannerList" role="status"></div>
  <p class="helper">使用 macOS「图像捕捉」可识别的彩色平板，优先 300 dpi。局域网包括 Wi-Fi 和有线连接。仅支持玻璃平板，不使用自动进纸器。</p>
  <p class="helper">「检测连接」只检查所选平板，不会扫描试卷。</p>`,
  btn('testScanner','检测连接','','','id="testScanner"')+(onForm?btn('close','完成','','primary'):btn('go:scan','前往扫描','scan','primary')),'small scanner-dialog')
 if(refresh)refreshScanners()
 updateScanners()
}
function chooseScanner(id){
 const d=scannerList?.find(d=>d.id===id)
 if(!d||scannerTest||scannerSearch)return
 if(scannerResult?.id!==id)scannerResult=null
 data.scanner=d
 scannerClaimed(d)
 save()
 updateScanners()
 $('#scannerList [aria-pressed="true"]')?.focus({preventScroll:true})
}
function testScanner(){
 const d=selectedScanner()
 if(!d||scannerSearch||scannerTest||scanInProgress)return
 scannerClaimed(d)
 scannerTest=request('checkScanner',{scanner:d.id}).then(info=>{
  recordScannerResult(d,true,'连接成功 · '+connectionName(info)+' · 平板彩色 '+info.dpi+' dpi · '+info.depth+' 位 / 通道')
 }).catch(error=>{
  recordScannerResult(d,false,error.message)
 }).finally(()=>{
  scannerTest=null
  updateScanners()
  checkScannerArrival()
 })
 updateScanners()
 return scannerTest
}
function keyControls(compact=false){
 if(!nativeKeychain)return ''
 const badge='<span class="tag" id="keyState" role="status">正在检查</span>'
 const edit=btn('keyEdit','填写 API Key','',compact?'link':'primary','id="keyEdit" disabled')
 if(compact)return `<div class="settings-row key-row"><span>DeepSeek API Key ${badge}</span>${edit}</div>`
 return `<section class="panel row key-panel" aria-labelledby="keyTitle">
 <span class="tile purple">${icon('key',24)}</span>
 <div class="key-copy"><div class="row"><h3 id="keyTitle">DeepSeek API Key</h3>${badge}</div>
 <p>保存到这台 Mac 的钥匙串，识别时自动使用。也可以不保存，每次识别时临时输入。</p></div>
 <div class="row">${edit}${btn('keyDelete','删除','','','id="keyDelete" aria-label="删除已保存的 API Key" hidden')}</div></section>`
}
function settings(){
 return `${lead('偏好设置','修改会自动保存到本机。')}
 ${keyControls()}
 ${backupUI.panel()}
 <div class="settings-grid"><section class="panel">${head('学生与复习')}
 <label class="control"><span>学生昵称 · 会印在练习卷上</span><input id="student" maxlength="12" value="${esc(data.name)}" placeholder="输入昵称"></label>
 <div class="settings-row">未掌握的题目<select id="days" aria-label="复习间隔">${[1,2,3,7].map(v=>opt(v,v+' 天后再练',data.days)).join('')}</select></div></section>
 <section class="panel">${head('扫描与识别')}
 <div class="settings-row">平板扫描${btn('device','<span data-scanner-name>'+esc(scannerLabel().name)+'</span>'+icon('next',15),'','link')}</div>
 <div class="settings-row">本地文字识别<strong>Apple Vision</strong></div>
 <div class="settings-row">云端识别<strong>DeepSeek · Flash</strong></div>
 <p class="helper">提交前请核对发送范围。${nativeKeychain?'':'识别时在系统保密输入框临时填写密钥。'}用量可在每页试卷的「识别记录」中查看。</p></section>
 <section class="panel">${head('组卷默认设置')}${formatControls(data)}<small>仅已确认的错题参与组卷。</small></section>
 <section class="panel">${head('本机资料',nativeKeychain?'storageSettings':'about',nativeKeychain?'资料存储位置':'查看说明')}
 <div class="settings-row"><span>试卷</span><strong>${paperCount()} 份 · ${catalog.length} 页</strong></div>
 <div class="settings-row"><span>已收录错题</span><strong>${data.boxes.length} 道</strong></div>
 <div class="settings-row"><span>索引历史</span>${btn('localHistory','查看本机历史','clock','link')}</div>
 <div class="settings-row"><span>本机服务</span>${btn('quit','退出拾题','local')}</div></section></div>`
}
function newScan(parent=null){
 scanForm={title:parent?.title||'',subject:parent?.subject||'数学',size:parent?.size||'A4',group:parent?.group||null}
 scanPage=null
}
function resumePage(p){
 current=p;scanPage=p;scanForm={title:p.title,subject:p.subject,size:p.size,group:p.group}
 go('scan',p)
}
// Bind the one approval to exactly the scans and originals shown on screen.
function recognitionScope(pages){
 return pages.map(p=>({id:p.id,sha:p.body,
  ...(!p.questions&&p.teacher?{originalVersion:p.teacher.version,originalSha:p.teacher.alignedSha}:{}),
  ...(p.retryAI?{retry:p.retryAI}:{}),...(p.recoverAI?{recoverAI:true}:{})}))
}
function retryConsent(pages,id){
 if(!pages.length)return ''
 return `<div class="notice caution">第 ${pages.map(p=>p.part).join('、')} 页上次请求没有可用的本机结果，重新发送可能再次计费。</div>
 <label class="agree"><input type="checkbox" id="${id}">我已了解，确认重新发送上述页面</label>`
}
function canStartAI(batch){
 const agree=$(batch?'#batchAgree':'#agree')
 return agree?.checked&&!agree.disabled&&$('#retryAIConsent')?.checked!==false
}
function recognitionConsent(pages,batch=false){
 const pending=examPending(pages),linked=pending.filter(p=>p.teacher)
 if(linked.some(p=>p.teacher.pendingAlignment))return '<div class="notice caution">原卷已保留。请先在「管理原卷」重新对齐或移除本页关联，再识别正文。</div>'
 const recover=pending.filter(p=>p.recoverAI),local=recover.length===pending.length
 const note=recover.length?'第 '+recover.map(p=>p.part).join('、')+' 页可在本机恢复识别结果，无需重发扫描正文。':''
 const message=local?(linked.length?'原题匹配仍会发送原版正文图、题面文字和选框位置，按用量计费。':''):linked.length?
  `DeepSeek 识别扫描正文后，自动逐题匹配${batch?'（已关联原版 '+linked.length+' 页）':''}。匹配按页另行调用，发送原版正文图、题面文字和选框位置。两步均按用量计费。`:
  '仅将扫描正文和学科发送给 DeepSeek，按用量计费。'
 const label=local&&!linked.length?'确认使用本机结果恢复排版':linked.length?'已核对扫描和原版正文，无个人信息，同意发送':'已检查正文完整，并排除姓名等个人信息'
 return `<div class="notice">${icon('info',16)}<span>${note+message}</span></div>
 ${retryConsent(pending.filter(p=>p.retryAI),'retryAIConsent')}
 <label class="agree"><input type="checkbox" id="${batch?'batchAgree':'agree'}" data-scope="${esc(JSON.stringify(recognitionScope(pages)))}" ${pending.every(p=>p.body)?'':'disabled'}>${label}</label>`
}
function approvedScope(pages,batch=false){
 const consent=$(batch?'#batchAgree':'#agree')
 if(!canStartAI(batch))return
 const scope=recognitionScope(pages)
 if(consent.dataset.scope!==JSON.stringify(scope)){
  consent.checked=false
  $(batch?'#runExam':'#startAI').disabled=true
  throw Error('正文或原版试卷已更改，请重新打开并核对。')
 }
 return scope
}
function taskRows(tasks){
 if(tasks.error)return '<p class="helper">'+esc(tasks.error)+'</p>'
 return [['recognize','扫描识别'],['match','原题匹配']].map(([kind,label])=>{
  const item=tasks[kind]
  if(!item)return ''
  const state={unknown:'结果未确认',received:'已收到结果',done:'已完成'}[item.state]
  const tokens=item.known?(item.known===item.count?'':'已知 ')+item.tokens+' tokens':'用量未知'
  const seconds=item.timed?' · '+(item.timed===item.count?'':'已知 ')+item.elapsed+' 秒':''
  return `<div class="settings-row">${label} · ${item.count} 次<strong>${state} · ${tokens+seconds}</strong></div>`
 }).join('')
}
function comparisonRecord(p){
 const report=autoReport(p)
 if(!report)return ''
 const matched=report.items?.filter(item=>item.matched).length
 const status=report.failed?'首次匹配未完成':`已定位 ${matched} / ${report.items.length} 道原题`
 const usage=report.usage
 return `<div class="settings-row">自动匹配<strong>${status}</strong></div>
 ${usage?`<div class="settings-row">匹配输入 / 输出<strong>${usage.prompt_tokens??'未知'} / ${usage.completion_tokens??'未知'} tokens</strong></div>`:''}`
}
function proofImage(p,original){
 const label=original?'原版正文':'扫描正文'
 return `<button type="button" class="proof-image" data-do="${original?'proofOriginal':'proofScan'}:${p.id}" aria-label="放大查看第 ${p.part} 页${label}">
  <img src="${fileURL(p,original?'aligned.png':'preview.jpg')}" alt="${label}"><span>${label} ${icon('search',14)}</span></button>`
}
function viewProof(p,original){
 const title='第 '+p.part+' 页 · '+(original?'原版正文':'扫描正文')
 const src=fileURL(p,original?'aligned.png':'preview.jpg')
 const zoom=$('.exam-approval .proof-zoom')
 if(zoom){
  zoom.hidden=false
  zoom.innerHTML=`<div class="splitrow"><h4>${title}</h4>${btn('proofBack','收起','close','link')}</div><img src="${src}" alt="${title}">`
  zoom.scrollIntoView({block:'start'})
 }else modal(title,`<div class="full-sheet"><img src="${src}" alt="${title}"></div>`,btn('close','返回检查','','primary'),'large')
}
function pageRecognitionLabel(p){
 const paired=p.teacher&&!p.teacher.pendingAlignment
 if(p.recoverAI)return paired?'恢复本机结果并匹配原题':'恢复本机结果'
 return paired?'识别错题并匹配原题':'AI 识别错题'
}
function scanActions(p,pages){
 const more=btn('again:'+p.id,'续扫一页','plus','grow')
 if(pages.length<2)return recognitionConsent([p])+
  btn('recognize',pageRecognitionLabel(p),'spark','primary wide tall','disabled id="startAI"')+
  `<div class="row scan-next">${more}</div>
   <p class="helper scan-tip">还有其他页？点击「续扫一页」，全部扫完后可一次识别整卷。</p>`
 const pending=examPending(pages),done=pages.length-pending.length
 const missing=pending.find(q=>!q.body),paired=pending.some(q=>q.teacher)
 const action=done?'继续识别整卷':paired?'整卷识别并匹配原题':'AI 识别整卷'
 const hint=missing?'第 '+missing.part+' 页需要先裁切正文。':done?
  '已识别 '+done+' 页，只处理剩余 '+pending.length+' 页。':'下一步核对各页正文，确认后逐页识别。'
 return `<div class="notice">${icon('info',17)}<span>共 ${pages.length} 页，当前第 ${p.part} 页。<br>${hint}</span></div>
  ${btn('confirmExam:'+p.id,missing?'裁切第 '+missing.part+' 页正文':action+' · '+pending.length+' 页',missing?'scan':'spark','primary wide tall block')}
  <div class="row scan-next">${more}${btn('confirmPage:'+p.id,'仅识别本页','','grow',p.body?'':'disabled')}</div>`
}
function scan(){
 const p=scanPage,form=scanForm,continued=!p&&form.group
 const pages=examPages(p||findPage(form.group))
 const canRead=p?.body
 const paired=canRead&&p.teacher&&!p.teacher.pendingAlignment
 const step=p?1:0
 const stages=['扫描试卷','AI 识别','校对错题','打印练习卷']
 return `${p?`<div class="row page-switch scan-pages">${pageNavigation(p,pages)}</div>`:''}
 <section class="panel steps">${stages.map((t,i)=>`<div class="${i===step?'now':i<step?'done':''}"><span>${i<step?icon('tick',15):i+1}</span>${t}</div>`).join('')}</section>
 <div class="columns scan-layout"><section class="panel">
 ${head(p?'检查正文':continued?'继续扫描':'新建试卷',p||continued?'go:scan':'','另扫新卷')}
 <div class="control"><button class="choice selected" id="scanDevice" data-do="device">${scannerCard(p)}</button></div>
 ${!p?`<label class="control"><span>试卷名称</span><input id="paperName" value="${esc(form.title)}" maxlength="60" placeholder="留空按日期和学科命名" ${continued?'disabled':''}></label>
 ${continued?`<div class="continue-box">已扫描 ${pages.length} 页 · 接下来扫描第 ${(pages.at(-1)?.part||0)+1} 页${btn('exam:'+pages[0].id,'查看已扫页面','','link')}</div>`:`<div class="control"><span>学科</span>${tabs(['数学','语文','英语'],form.subject,'subject')}</div>
 <div class="control"><span>试卷规格</span>${tabs(['A4 单页','A3 对折'],form.size==='A4'?'A4 单页':'A3 对折','size')}</div>`}
 <div class="notice">${icon('info',17)}${form.size==='A4'?'将试卷正面朝下，对齐扫描玻璃板角标。':'按印刷页码依次扫每个 A4 面。双面 A3 通常扫 4 次，第 2 页起点「续扫一页」，扫完后点整卷识别按钮。'}</div>
 ${btn('startScan','开始扫描','scan','primary wide tall block')}
 <input type="file" id="uploadImage" hidden accept=".tiff,.tif,image/jpeg,image/png,image/webp">
 ${btn('import','导入已有扫描图片','folder','wide block')}`:`
 <div class="settings-row"><span>学科</span><strong>${p.subject}</strong></div>
 <div class="settings-row"><span>本地 OCR</span><strong>${canRead?'已识别 '+p.ocr+' 个文字区域':'未确定范围'}</strong></div>
 <div class="settings-row"><span>正文范围</span>${btn('adjust','裁切 / 旋转','scan','link')}</div>
 <div class="settings-row scan-source"><span>原版试卷 · 可选</span>${sourceButton(p)}</div>
 ${keyControls(true)}
 ${p.warning?`<div class="notice caution">${icon('info',16)}${esc(p.warning)}</div>`:''}
 ${scanActions(p,pages)}`}
 </section><section class="panel scanner"><div class="splitrow"><h3>${p?(canRead?(pages.length>1?'第 '+p.part+' 页正文':'将发送的正文'):'整页预览 · 仅本机'):'扫描预览'}</h3>
 ${tag(paired?(p.teacher.reliable?'自动匹配原题':'请核对对齐位置'):p?(canRead?'正文已裁切':'需要手动裁切'):'等待扫描',p&&(!canRead||paired&&!p.teacher.reliable)?'orange':'purple')}</div>
 ${paired?`<div class="scan-board proof-pair">${proofImage(p,false)}${proofImage(p,true)}</div>
 <small>点击图片放大检查。请确认两份正文对应同一页，题目和配图完整。</small>`:`
 <div class="scan-board">${p?`<button data-do="${canRead?'original:'+p.id:'adjust'}" class="scan-result"><img src="${fileURL(p,canRead?'preview.jpg':'original.jpg')}" alt="扫描件"></button>`:`<div class="drop"><div>${$('#heroArt').innerHTML}</div><h3>准备好试卷后开始扫描</h3><p>先在本机定位正文，再核对发送区域。</p></div>`}</div>
 <div class="splitrow"><small>${canRead?p.shape.join(' × ')+' 像素':p?'先框选试题，再进行识别。':'扫完一页即可添加原版 PDF 或图片。'}</small>${canRead?btn('original:'+p.id,'放大查看','eye','link'):''}</div>
 `}
 </section></div>`
}
// Only the local job ID and routing information survive a web view reload.
// A lost status response must never resubmit a paid recognition request.
const aiJobs=['recognize','recognizeGroup','matchPDF']
function savedTask(){
 try{
  const t=JSON.parse(sessionStorage.getItem('activeTask'))
  if(t&&aiJobs.includes(t.kind)&&/^[a-f0-9]{24}$/.test(t.job))return t
 }catch{}
 return null
}
function resumeTask(task){
 return task.kind==='matchPDF'?runSourceMatch(null,task):perform(task.kind,{},null,task)
}
async function watchJob(kind,job,group){
 const ai=aiJobs.includes(kind)
 if(ai)sessionStorage.setItem('activeTask',JSON.stringify({kind,job,group}))
 let failures=0,last={kind}
 for(;;){
  let info
  try{
   info=await request('job/'+job)
  }catch(error){
   if(!error.disconnected){
    if(ai)sessionStorage.removeItem('activeTask')
    throw error
   }
   if(++failures>5){
    if(!ai)throw error
    throw Object.assign(Error('本机连接中断，任务可能仍在进行。请重新查看进度，无需再次提交识别。'),{checkProgress:true})
   }
   progress('正在重新连接本机服务，继续查看原任务进度…',last)
   await new Promise(resolve=>setTimeout(resolve,Math.min(2000,failures*500)))
   continue
  }
  failures=0
  last=info
  if(info.status==='done'||info.status==='error'){
   if(ai)sessionStorage.removeItem('activeTask')
   if(info.status==='error')throw Object.assign(Error(info.message),{stage:info.stage})
   if(['scan','import','recognizeGroup'].includes(kind))progress(info.message,info)
   return info.result
  }
  progress(info.message,info)
  await new Promise(resolve=>setTimeout(resolve,kind==='scan'?280:450))
 }
}
async function perform(kind,params={},file=null,resume=null){
 if(busy)return
 let scanning=null
 if(kind==='scan')scanInProgress=true
 busy=true
 try{
  await flush()
  closeDialog()
  const part=params.group?(examPages(findPage(params.group)).at(-1)?.part||0)+1:1
  progress('正在准备本机任务…',resume||{kind,part})
  if(kind==='scan'&&!resume){
   progress('正在查找 USB 和局域网扫描仪…',{kind,part})
   if(scannerTest)await scannerTest
   if(scannerSearch||!scannerList?.length)await refreshScanners()
   const d=selectedScanner()
   if(!d){device(false);return}
   scanning=d
   scannerClaimed(d)
   params={...params,scanner:d.id}
   if(!data.scanner){data.scanner=d;save();await flush()}
  }
  const {job}=resume||await request(kind,params,file)
  const result=await watchJob(kind,job,params.group||resume?.group)
  if(scanning)recordScannerResult(scanning,true,'已通过 '+connectionName(scanning)+' 完成扫描')
  await reloadLibrary()
  current=findPage(result.id)
  if(!current)throw Error('试卷尚未保存，请检查磁盘。')
  if(kind==='recognizeGroup'){
   const pages=examPages(current),first=examReview(pages)[0]
   openEditor((first||current).id,true)
   const failed=pages.filter(p=>autoReport(p)?.failed)
   toast(failed.length?'识别结果已保存，第 '+failed.map(p=>p.part).join('、')+' 页原题匹配未完成':'全卷 '+pages.length+' 页已识别，请按页校对')
  }else if(kind==='recognize'){
   openEditor(current.id)
   if(autoReport(current)?.failed)toast('识别结果已保存，可在「校对错题」中重新匹配原题')
  }
  else if(['linkPDF','pdf','detach'].includes(kind)){
   await afterSourceChange(kind,params,result)
  }else if(kind==='repairPage'){
   refreshPaperViews()
   go('papers')
   toast('已从本机记录重建校对页，请核对题面和选框')
  }else if(kind==='rename'){
   if(inExam())openExam(current,focus)
   else go('papers')
   toast('已更新名称')
  }else resumePage(current)
 }catch(error){
  if(kind==='scan'){
   scannerLastSearch=0
   if(error.stage==='scan')scannerResult=null
   if(scanning && error.stage==='connect')recordScannerResult(scanning,false,error.message)
   updateScanners()
  }
  if(['scan','import','recoverScan'].includes(kind)&&!dirty&&!saving){
   try{await reloadLibrary()}catch{}
   if(unfinishedScans.some(s=>!s.trashed))error.message+=' 可在「试卷管理 → 未完成扫描」查看已保存的原图。'
  }
  if(kind==='recognize'&&!error.checkProgress&&!dirty&&!saving){
   const id=params.id||scanPage?.id
   await reloadLibrary()
   const page=findPage(id)
   if(page&&!page.questions)resumePage(page)
  }
  if(kind==='recognizeGroup'&&!error.checkProgress&&!dirty&&!saving){
   await reloadLibrary()
   const pages=catalog.filter(p=>p.group===(params.group||resume?.group)).sort((a,b)=>a.part-b.part)
   openExam(examPending(pages)[0]||pages[0],{batch:true})
  }
  throw error
 }finally{
  finishProgress()
  busy=false
  if(kind==='scan'){
   scanInProgress=false
   if(scannerAuto&&!scannerList&&!scannerError)refreshScanners()
   else checkScannerArrival()
  }
 }
}
function cropDialog(pdf=false){
 const doc=pdf?pdfSession:null
 if(pdf&&!doc?.ready)return
 const p=pdf?doc.p:current
 const saved=pdf?(doc.rect??(differentSource(doc)||p.teacher.pendingAlignment?null:p.teacher.rect)):p.rect
 const full=[0,0,1,1]
 let rect=(saved||full).slice()
 const isFull=()=>rect.every((v,i)=>v===full[i])
 const src=pdf?doc.fullSrc:fileURL(p,'original.jpg')
 modal(pdf?'框选原版试卷中相同的正文区域':'调整试卷正文',`<p>在图上拖出范围，或拖动四角微调。${pdf?'请选取和右侧扫描图相同的正文。':'保留题号和完整题目，避开姓名、学校及班级。'}</p>
 <div class="crop-wrap ${pdf?'paired':''}"><div class="crop-surface"><img draggable="false" alt="原始页面" src="${src}"><div id="selection">${['nw','ne','sw','se'].map(x=>`<i data-handle="${x}"></i>`).join('')}</div></div>${pdf?`<img src="${fileURL(p,'preview.jpg')}" alt="正文对照">`:''}</div>`,
 btn('fullCrop','整页')+(!pdf?btn('rotate','顺时针旋转 90°','reset'):'')+'<div class="grow"></div>'+btn(pdf?'returnPDF':'close','取消')+btn('cropNow',pdf?'应用选框':'裁切并重新 OCR','tick','primary'),'large')
 const board=$('.crop-surface'),box=$('#selection')
 const paint=()=>Object.assign(box.style,{left:rect[0]*100+'%',top:rect[1]*100+'%',width:(rect[2]-rect[0])*100+'%',height:(rect[3]-rect[1])*100+'%',cursor:isFull()?'crosshair':'move'})
 function point(e){
  const r=board.getBoundingClientRect()
  return [Math.max(0,Math.min(1,(e.clientX-r.left)/r.width)),Math.max(0,Math.min(1,(e.clientY-r.top)/r.height))]
 }
 board.onpointerdown=e=>{
  e.preventDefault()
  board.setPointerCapture(e.pointerId)
  const h=e.target.dataset.handle
  const a=h?[rect[h.endsWith('w')?2:0],rect[h.startsWith('n')?3:1]]:point(e)
  const start=rect.slice(),move=e.target===box&&!isFull()
  board.onpointermove=ev=>{
   const [x,y]=point(ev)
   if(move){
    const dx=Math.min(1-start[2],Math.max(-start[0],x-a[0])),dy=Math.min(1-start[3],Math.max(-start[1],y-a[1]))
    rect=start.map((n,i)=>n+(i%2?dy:dx))
   }else rect=[Math.min(a[0],x),Math.min(a[1],y),Math.max(a[0],x),Math.max(a[1],y)]
   paint()
  }
  board.onlostpointercapture=()=>board.onpointermove=null
 }
 $('[data-do=fullCrop]').onclick=()=>{rect=full.slice();paint()}
 $('[data-do=cropNow]').onclick=()=>{
  if(Math.min(rect[2]-rect[0],rect[3]-rect[1])<.04)return toast('选区太小，请重新选择')
  if(pdf){
   doc.rect=!saved&&isFull()?null:rect
   return renderManager(doc)
  }
  perform('crop',{id:p.id,rect,angle:p.angle}).catch(showError)
 }
 paint()
}


async function handleLive(a,k){
 if(a.startsWith('backup'))return backupUI.action(a,k)
 switch(a){
  case 'localHistory':return showHistory()
  case 'scanInbox':return scanInbox(k==='trash')
  case 'scanPreview':return previewScan(k)
  case 'recoverScan':return recoverScan(k)
  case 'discardScan':case 'returnScan':return changeScanTrash(k,a==='discardScan')
  case 'retrySave':await flush();closeDialog();return toast('已保存')
  case 'keepEdits':return keepEdits()
  case 'chooseIndex':return chooseIndex(k)
  case 'restoreIndex':return restoreIndex(k)
  case 'useIndex':return desktopSend('backupSwitch',{key:k})
  case 'pageIssues':return showPageIssues()
  case 'repairPage':return perform('repairPage',{id:k})
  case 'storageSettings':return storageSettings()
  case 'storageCopy':case 'storageSwitch':case 'storageReveal':desktopSend(a);break
  case 'keyStatus':case 'keyEdit':case 'keyDelete':desktopSend(a);break
  case 'reviewNext':return openEditor(ready().find(p=>draft(p).some(b=>!b.ok))?.id||current?.id,true)
  case 'checkProgress':{
   const task=savedTask()
   closeDialog()
   if(task)return resumeTask(task)
   break
  }
  case 'startScan':return perform('scan',scanForm)
  case 'refreshScanners':return refreshScanners(true)
  case 'chooseScanner':return chooseScanner(k)
  case 'testScanner':return testScanner()
  case 'size':scanForm.size=k.slice(0,2);render();break
  case 'subject':scanForm.subject=k;render();break
  case 'import':$('#uploadImage').click();break
  case 'again':newScan(findPage(k));go('scan',true);break
  case 'adjust':cropDialog();break
  case 'rotate':return perform('crop',{id:current.id,angle:(current.angle+90)%360})
  case 'proofOriginal':case 'proofScan':return viewProof(findPage(k),a==='proofOriginal')
  case 'proofBack':{
   const zoom=$('.exam-approval .proof-zoom')
   zoom.hidden=true
   zoom.replaceChildren()
   $('.exam-approval .modbody').scrollTop=0
   break
  }
  case 'recognize':{
   if(!scanPage||route!=='scan')return
   const scope=approvedScope([scanPage])
   if(scope)return perform('recognize',scope[0])
   break
  }
  case 'pdf':return pdfDialog(findPage(k))
  case 'returnPDF':return renderManager(pdfSession)
  case 'pdfCrop':return cropDialog(true)
  case 'detach':return perform('detach',{id:pdfSession.p.id})
  case 'original':case 'clean':current=findPage(k);showPaper(a);break
  case 'runInfo':{
   const p=findPage(k)
   const usage=p.usage||{},recorded=examPages(p).filter(q=>q.questions||q.aiTasks||q.recoverAI)
   modal('识别记录',`${pageSwitcher(p,recorded,'runInfo')}<h4>${esc(pageName(p))}</h4><p>${esc(p.source)} · ${p.date}</p>
    <div id="taskReceipts" aria-live="polite"></div>
    ${p.questions?`
    <div class="settings-row">本地 OCR<strong>Apple Vision · ${p.ocr} 个文字区域</strong></div>
    <div class="settings-row">正文大小<strong>${p.shape.join(' × ')} 像素</strong></div>
    <div class="settings-row">云端识别<strong>${esc(p.model)} · ${p.elapsed} 秒</strong></div>
    <div class="settings-row">输入 / 输出<strong>${usage.prompt_tokens??'未知'} / ${usage.completion_tokens??'未知'} tokens</strong></div>
    <div class="settings-row">初次识别<strong>${p.total} 个题目区域</strong></div>
    <div class="settings-row">本地复核<strong>预选 ${p.selected} 道，含 ${p.uncertain} 道存疑</strong></div>
    ${comparisonRecord(p)}
    <p class="helper">预选结合云端结果、题目位置与红笔交叉笔画。最终收录以人工确认的清单为准。</p>`:
    '<p>'+(p.recoverAI?'已有本机结果，可继续恢复排版。':p.retryAI?'本次结果未确认，重发可能再次计费。':'请核对当前正文范围。')+'</p>'}`,btn('close','关闭')+btn('correct:'+k,p.questions?'校对错题':'检查正文','pencil','primary'),'small')
   revealPageNumber($('.dialog'))
   const slot=$('#taskReceipts')
   try{
    const rows=taskRows(await request('aiTasks/'+p.id))
    if(rows&&slot.isConnected)slot.innerHTML=rows+'<p class="helper">汇总自 1.15.4 起的请求。次数包含未确认请求，用量和耗时仅合计已收到的回执。</p>'
   }catch{
    if(slot.isConnected)slot.textContent='暂时无法读取请求用量，请稍后重试。'
   }
   break
  }
  case 'removePaper':return askRemovePaper(k)
  case 'deletedPapers':return showDeletedPapers()
  case 'confirmRemovePaper':case 'restorePaper':return changePaperVisibility(a,k)
  case 'rename':
   current=findPage(k)
   modal('重命名试卷',`<label class="control">同一份试卷的所有页面会一起更名<input id="rename" value="${esc(current.title)}" maxlength="60"></label>`,btn('close','取消')+btn('doRename','保存','','primary'),'small')
   break
  case 'doRename':return perform('rename',{id:current.id,title:$('#rename').value})
  default:return handleSource(a,k)
  case 'quit':{
   if(desktopSend('quit'))return
   await flush()
   await request('quit',{})
   document.body.innerHTML='<div class="empty"><h2>已退出拾题</h2><p>错题本已保存在本机。可以关闭此页，下次双击拾题重新打开。</p></div>'
   break
  }
 }
}
document.addEventListener('input',({target:t})=>{
 if(t.id==='paperName')scanForm.title=t.value
 if(['agree','batchAgree','retryAIConsent'].includes(t.id)){
  const batch=!!$('#batchAgree'),submit=$(batch?'#runExam':'#startAI')
  if(submit)submit.disabled=!canStartAI(batch)
 }
})
document.addEventListener('change',({target:t})=>{
 if(t.id==='uploadImage'&&t.files[0])perform('import',scanForm,t.files[0]).catch(showError)
 if(t.id==='uploadPDF'&&t.files.length)readOriginalFiles(t.files)
})
async function boot(){
 const snapshot=await request('library')
 if(snapshot.recovery)return openRecovery()
 loadLibrary(snapshot)
 go('home')
 desktopSend('ready')
 const task=snapshot.job||savedTask()
 if(task)await resumeTask(task).catch(showError)
}
boot().catch(e=>{$('#view').innerHTML=empty('无法载入本机资料，请双击拾题重新打开。');showError(e)})
