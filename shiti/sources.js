// Import and alignment are local. Only an approved comparison sends a crop.
let pdfSession=null
// A single-sheet inspection lasts only for this editor. A linked page always
// reopens next to its original, even if another page was viewed on its own.
const compareChoices=new Map()
const compareRequested=p=>!blank&&(!!p.teacher||compareChoices.get(p.group)===true)
const halfNames={full:'整页',left:'左半页',right:'右半页'}
const halfOptions=(part)=>Object.entries(halfNames).map(([k,v])=>opt(k,v,part)).join('')
const editorWindow=()=>$('#editor')?.contentWindow

function sourceButton(p,pages=[p]){
 const linked=pages.filter(q=>q.teacher)
 const pending=linked.find(q=>q.teacher.pendingAlignment)
 if(pending)return btn('pdf:'+pending.id,'管理原卷 '+tag('待重新对齐','orange'),'file','source-button')
 if(!linked.length)return btn('pdf:'+p.id,'添加原卷','upload','source-button soft','aria-label="添加原卷" title="添加原卷"')
 const partial=linked.length<pages.length
 const aligned=linked.every(q=>q.teacher.reliable)
 const status=partial?linked.length+'/'+pages.length+' 页':aligned?'已对齐':'待核对'
 return btn('pdf:'+(p.teacher?p:linked[0]).id,'管理原卷 '+tag(status,!aligned?'orange':partial?'purple':'green'),'file','source-button')
}
function addCurrentPDF(){
 if($('.dialog'))return toast('请先关闭当前对话框')
 const p=inExam()?findPage(focus.page):route==='spark'?current:route==='scan'?scanPage:null
 if(p)return pdfDialog(p)
 if(paperCount()===1)return pdfDialog(examGroups()[0][0])
 go(catalog.length?'papers':'scan')
 toast(catalog.length?'请在对应试卷上点「添加原卷」':'先扫描或导入批改卷，随后可添加原版 PDF 或图片')
}
function setComparing(on){
 if(route!=='spark')return
 if(!current.teacher)compareChoices.set(current.group,!!on)
}
function openComparison(p){
 if(!p.teacher)compareChoices.set(p.group,true)
 if(route==='spark'&&current===p&&editorWindow()?.setComparison){
  closeDialog()
  return editorWindow().setComparison(true)
 }
 openEditor(p.id,true)
}
function resetPDFDialog(){pdfSession=null}
function pickerFile(){
 return '<input type="file" hidden multiple id="uploadPDF" accept=".pdf,.jpg,.jpeg,.png,.heic,.heif,.tif,.tiff,.webp,application/pdf,image/jpeg,image/png,image/heic,image/heif,image/tiff,image/webp">'
}
function pdfDialog(p){
 if(!p)return
 const group=examPages(p)
 if(!group.some(q=>q.body)||p.teacher?.pendingAlignment&&!p.body){
  modal('请先裁切正文','<p>需要先确认批改卷的正文范围，才能与原版试卷对齐。</p>',btn('correct:'+p.id,'裁切本页','scan','primary'),'small')
  return
 }
 const t=p.teacher
 const doc=pdfSession={p,group,serial:0,cache:new Map()}
 if(t)doc.choice={number:t.number,rotation:t.rotation||0,half:t.half||'full'}
 renderManager(doc)
}
function differentSource(doc){
 const {number,rotation,half}=doc.choice,t=doc.p.teacher
 return number!==t.number||rotation!==(t.rotation||0)||half!==(t.half||'full')
}
function mappingChanged(doc){
 return !!doc.p.teacher.pendingAlignment||differentSource(doc)||!!doc.rect?.some((v,i)=>v!==doc.p.teacher.rect?.[i])
}
function sourceDescription(doc){
 const {number,rotation,half}=doc.choice
 const label=doc.p.teacher.kind==='images'?'图片第 '+number+' 张':'PDF 第 '+number+' 页'
 return label+' · '+halfNames[half]+(rotation?' · 顺时针 '+rotation+'°':'')
}
function renderManager(doc){
 const {p,group,editing,choice}=doc,t=p.teacher
 const managing=group.some(q=>q.teacher)
 const replace=btn('choosePDF','重新关联原卷','upload','',editing?'disabled':'title="选择原卷 PDF 或图片，重新核对页码和对齐位置"')
 const head=`<div class="source-doc"><h4>${esc(p.title)}</h4>${t?replace:tag('扫描件 '+group.length+' 页','purple')}</div>`
 const pager=managing?`<div class="source-pages"><strong>扫描页</strong>${pageSwitcher(p,group,'sourcePage')||'第 '+p.part+' 页'}<div class="grow"></div>
 ${t?'<div id="mappingStatus" role="status"></div>':tag(p.body?'未关联原卷':'待裁切','orange')}</div>`:''
 const error='<p id="pdfError" role="alert"></p>'
 if(!t){
  const drop=`<div class="pdf-drop" id="pdfDrop"><div class="pdf-symbol">${icon('papers',30)}</div><h3>将原版空白试卷拖到这里</h3>
  <p>支持一份 PDF 或一张、多张图片，可按整页或左右半页配对。</p>
  ${btn('choosePDF','选择 PDF 或图片','upload','primary')}<small>JPG、PNG、HEIC、HEIF、WebP、TIFF</small><small>在本机导入和对齐 · 文件合计不超过 100 MB</small></div>`
  modal(managing?'管理原卷':'添加原卷',head+pager+pickerFile()+drop+error,'','source-dialog'+(managing?' attached':''))
 }else{
  const images=t.kind==='images'
  const controls=editing?`<div class="pdf-controls">
   <div class="pdf-field">${images?'图片序号':'PDF 页码'}<select id="pdfPage" aria-label="${images?'图片序号':'PDF 页码'}">
   ${Array.from({length:t.count},(_,i)=>opt(i+1,'第 '+(i+1)+(images?' 张':' 页'),choice.number)).join('')}</select></div>
   <div class="pdf-field">旋转<select id="pdfRotation" aria-label="顺时针旋转">${rotationOpts(choice.rotation)}</select></div>
   <div class="pdf-field">版面<select id="pdfPart" aria-label="原版试卷版面">${halfOptions(choice.half)}</select></div>
   ${btn('pdfCrop','手动框选','scan')}</div>`:''
  const body=`<section class="saved-pdf" id="pdfDrop">${head+pager+pickerFile()+controls+error}
   <div class="align-compare"><div><strong>批改卷正文</strong><img src="${fileURL(p,'preview.jpg')}" alt="批改卷正文"></div>
   <div><strong>原版试卷</strong><img id="sourcePreview" src="${fileURL(p,t.pendingAlignment?'pdf.png':'aligned.png')}" alt="原版试卷预览"></div></div></section>`
  const actions=editing?'<small class="grow" id="mappingHint"></small>'+btn('cancelMapping','取消调整')+
   btn('saveAlignment','保存并重新对齐','','primary','id="saveAlignment" disabled'):
   btn('removePdf','移除本页','trash','link remove-source')+'<div class="grow"></div>'+btn('editMapping',t.pendingAlignment?'重新对齐':'调整匹配位置','pencil')+btn('close','完成','','primary')
  modal('管理原卷',body,actions,'source-dialog attached'+(editing?' adjusting':''))
  if(editing)$('.pdf-controls').onchange=()=>{
   doc.choice={number:Number($('#pdfPage').value),rotation:Number($('#pdfRotation').value),half:$('#pdfPart').value}
   doc.rect=null
   refreshMapping(doc)
  }
  refreshMapping(doc)
 }
 revealPageNumber($('.source-dialog'))
 if(!editing)bindDrop(doc)
}
async function originalImage(src){
 const img=new Image()
 img.src=src
 await img.decode()
 return img
}
// Cache only the last two unrotated sheets in this dialog. Rotation and
// splitting use the same order as the high-resolution render on save.
function rawSheet(doc,number){
 if(!doc.cache.has(number)){
  if(doc.cache.size>=2)doc.cache.delete(doc.cache.keys().next().value)
  const job=request('previewOriginal',{id:doc.p.id,version:doc.p.teacher.version,number}).then(r=>originalImage(r.src))
  doc.cache.set(number,job)
  job.catch(()=>{if(doc.cache.get(number)===job)doc.cache.delete(number)})
 }
 return doc.cache.get(number)
}
function renderSheet(img,{rotation=0,half='full'}={},rect=[0,0,1,1]){
 const canvas=document.createElement('canvas')
 const w=rotation%180?img.naturalHeight:img.naturalWidth,h=rotation%180?img.naturalWidth:img.naturalHeight
 const width=half==='full'?w:Math.floor(w/2)
 canvas.width=Math.max(1,Math.round(width*(rect[2]-rect[0])))
 canvas.height=Math.max(1,Math.round(h*(rect[3]-rect[1])))
 const ctx=canvas.getContext('2d')
 ctx.translate(w/2-(half==='right'?w-width:0)-width*rect[0],h/2-h*rect[1])
 ctx.rotate(rotation*Math.PI/180)
 ctx.drawImage(img,-img.naturalWidth/2,-img.naturalHeight/2)
 return canvas.toDataURL('image/jpeg',.95)
}
async function refreshMapping(doc){
 const {p,choice,rect}=doc,t=p.teacher
 const seq=++doc.serial,changed=mappingChanged(doc)
 const preview=$('#sourcePreview'),save=$('#saveAlignment'),crop=$('[data-do="pdfCrop"]')
 const active=()=>pdfSession===doc&&seq===doc.serial&&preview.isConnected
 $('#mappingStatus').innerHTML=tag(t.pendingAlignment?'待重新对齐':changed?'未保存':t.reliable?'已对齐':'请核对位置',!changed&&t.reliable?'green':'orange')+sourceDescription(doc)
 if(!save)return
 $('#pdfError').textContent=''
 const notice=p.questions?'保存后需重新匹配本页原题。':'仅更新当前扫描页。'
 $('#mappingHint').textContent=changed?notice+(doc.group.length>1?'切页会放弃修改。':''):''
 doc.ready=false
 save.disabled=crop.disabled=true
 preview.setAttribute('aria-busy','true')
 try{
  let full=fileURL(p,'pdf.png'),src=t.pendingAlignment?full:fileURL(p,'aligned.png')
  if(differentSource(doc)){
   const img=await rawSheet(doc,choice.number)
   if(!active())return
   src=full=renderSheet(img,choice)
  }
  if(changed&&rect){
   const img=await originalImage(full)
   if(!active())return
   src=renderSheet(img,{},rect)
  }
  preview.src=src
  await preview.decode()
  if(!active())return
  preview.style.visibility=''
  doc.fullSrc=full
  doc.ready=true
  save.disabled=!changed
  crop.disabled=false
 }catch(e){
  if(!active())return
  preview.style.visibility='hidden'
  $('#pdfError').innerHTML=esc(e.name==='EncodingError'?'原版预览加载失败。':e.message)+btn('retryMapping','重试','','link')
 }finally{
  if(active())preview.removeAttribute('aria-busy')
 }
}
async function saveAlignment(doc){
 if(!doc?.ready||!mappingChanged(doc))return
 const {p,choice,rect}=doc
 try{
  await perform('pdf',{id:p.id,version:p.teacher.version,...choice,...(rect?{rect}:{})})
 }catch(e){
  if(e.checkProgress)throw e
  pdfSession=doc
  renderManager(doc)
  $('#pdfError').textContent=e.message
 }
}
function bindDrop(doc){
 const zone=$('#pdfDrop')||$('.source-map')
 if(!zone)return
 zone.ondragover=e=>{e.preventDefault();zone.classList.add('drag')}
 zone.ondragleave=e=>{if(!zone.contains(e.relatedTarget))zone.classList.remove('drag')}
 zone.ondrop=e=>{
  e.preventDefault()
  zone.classList.remove('drag')
  if(pdfSession===doc&&e.dataTransfer.files.length)readOriginalFiles(e.dataTransfer.files)
 }
}
async function readOriginalFiles(selection){
 const doc=pdfSession
 if(!doc||doc.loading)return
 const files=Array.from(selection)
 if(!files.length)return
 const error=$('#pdfError'),choose=$('[data-do="choosePDF"]')
 const text=choose.innerHTML
 const lock=$$('.dialog button:not(:disabled):not([data-do="close"]),.dialog input:not(:disabled),.dialog select:not(:disabled)')
 doc.loading=true
 error.textContent=''
 lock.forEach(b=>b.disabled=true)
 try{
  if(files.some(f=>!f.size))throw Error('选中的文件为空，请重新选择。')
  if(files.reduce((sum,f)=>sum+f.size,0)>100*1024*1024)throw Error('文件合计不能超过 100 MB，请减少图片数量或缩小文件。')
  const pdfs=files.filter(f=>f.type==='application/pdf'||/\.pdf$/i.test(f.name))
  if(pdfs.length&&files.length>1)throw Error('PDF 请一次选择一份，图片可多选。两种类型请分开导入。')
  let file=pdfs[0],names=null
  if(!file){
   if(files.length>200)throw Error('一次最多选择 200 张图片。')
   if(files.some(f=>!/\.(png|jpe?g|heic|heif|tiff?|webp)$/i.test(f.name)&&!/^image\/(png|jpeg|heic|heif|tiff|webp)$/i.test(f.type)))
    throw Error('请选择 PDF 或 JPG、PNG、HEIC、HEIF、WebP、TIFF 图片。')
   files.sort((a,b)=>a.name.localeCompare(b.name,'zh-CN',{numeric:true}))
   names=files.map(f=>f.name)
   choose.textContent='正在读取 '+files.length+' 张图片…'
   file=await request('originalImages',{sizes:files.map(f=>f.size)},new Blob(files))
   if(doc!==pdfSession)return
  }
  choose.textContent='正在匹配扫描件…'
  const info=await request('inspectPDF',{id:doc.p.id},file)
  if(doc!==pdfSession)return
  if(names&&names.length!==info.count)throw Error('图片数量和生成的页数不一致，请重新选择。')
  Object.assign(doc,{file,names,info})
  const guess=info.suggestion
  const landscape=info.pages[0].width>info.pages[0].height*1.12
  doc.rotation=guess?.rotation||0
  doc.layout=guess?.layout||(landscape&&doc.group.length===2*info.count?'spread':'full')
  doc.auto=!!guess
  initMapping(doc)
  if(guess)for(const pair of guess.matches){
   const row=doc.rows.find(row=>row.page.id===pair.id)
   if(row&&row.page.body)Object.assign(row,{number:pair.number,half:pair.half})
  }
  showMapping(doc)
 }catch(e){
  if(doc!==pdfSession)return
  error.textContent=e.message
 }finally{
  doc.loading=false
  if(choose.isConnected){
   choose.innerHTML=text
   lock.forEach(b=>b.disabled=false)
   $('#uploadPDF').value=''
  }
 }
}
function rotationOpts(value){
 return [0,90,180,270].map(a=>opt(a,a?'顺时针 '+a+'°':'不旋转',value)).join('')
}
function initMapping(doc){
 const {info,group,p,layout}=doc
 doc.rows=group.map((page,i)=>{
  const slot=layout==='book'?[1,2,3,0][i]:i
  let number=layout==='full'?i+1:1+Math.floor(slot/2)
  let half=layout==='full'||layout==='current'?'full':slot%2?'right':'left'
  if(layout==='current'||(info.count===1&&layout==='full'))number=page.id===p.id?1:0
  if(!page.body||number>info.count)number=0
  return {page,number,half}
 })
}
function previewThumb(doc,row){
 if(!row.number)return '<span class="pdf-skip">跳过</span>'
 const source=doc.info.pages[row.number-1]
 const rotate=doc.rotation%180!==0
 const w=rotate?source.height:source.width,h=rotate?source.width:source.height
 const ratio=(row.half==='full'?1:.5)*w/h
 const width=Math.min(78,91*ratio),height=width/ratio
 const fullWidth=width*(row.half==='full'?1:2)
 return `<div class="pdf-thumb" style="width:${width}px;height:${height}px"><img alt="原版第 ${row.number} 页${halfNames[row.half]}" src="${source.thumb}" style="width:${rotate?height:fullWidth}px;height:${rotate?fullWidth:height}px;left:${row.half==='right'?0:fullWidth/2}px;transform:translate(-50%,-50%) rotate(${doc.rotation}deg)"></div>`
}
function drawPairs(doc){
 const container=$('#sourcePairs')
 container.innerHTML=doc.rows.map(({page,number,half},i)=>{
  const opts=Array.from({length:doc.info.count},(_,j)=>opt(j+1,doc.names?esc((j+1)+' · '+doc.names[j]):'PDF 第 '+(j+1)+' 页',number)).join('')
  return `<div class="pdf-pair ${number?'':'skipped'}">
  <div class="pair-images"><div>${examThumb(page)}</div>${icon('right',16)}<div class="dest">${previewThumb(doc,doc.rows[i])}</div></div>
  <div class="pair-input"><div class="splitrow"><strong>扫描第 ${page.part} 页</strong>${!page.body?tag('待裁切','orange'):page.teacher?tag('已有原版','purple'):''}</div>
  <select id="pairPage${i}" data-row="${i}" data-type="number" aria-label="第 ${page.part} 页对应的原版页码" ${page.body?'':'disabled'}>${opt(0,'跳过此页',number)+opts}</select>
  <select id="pairHalf${i}" data-row="${i}" data-type="half" aria-label="第 ${page.part} 页版面" ${page.body?'':'disabled'}>${halfOptions(half)}</select></div></div>`
 }).join('')
 pickers.mount(container)
 updateMapping(doc)
}
function updateMapping(doc){
 const rows=doc.rows.filter(row=>row.number)
 const button=$('#linkPDF')
 button.disabled=!rows.length
 button.innerHTML=icon('compare')+'对齐并查看 · '+rows.length+' 页'
 const overwrite=rows.filter(row=>row.page.teacher).length
 const dup=new Set(rows.map(r=>r.number+'-'+r.half)).size!==rows.length
 const hint=$('#pairHint')
 hint.textContent=(dup?'有重复对应，请检查。':'')+(overwrite?'将替换 '+overwrite+' 页的原版，重练默认使用新原题。':'')+(!dup&&!overwrite?'请核对题号和方向。错题选框会保留。':'')
 hint.classList.toggle('warning',!!overwrite||dup)
 $('#matchNote').textContent=doc.auto?'已按题面自动匹配，可手动调整':'请核对对应页'
}
function showMapping(doc){
 const layouts=[['full','按页对应'],['spread','左右拆页']]
 if(doc.group.length===4&&doc.info.count===2)layouts.push(['book','对折 · 封面在右'])
 if(doc.group.length>1)layouts.push(['current','仅当前第 '+doc.p.part+' 页'])
 const label=doc.names?(doc.names.length===1?doc.names[0]:'原版图片 · '+doc.names.length+' 张'):doc.file.name
 const summary=doc.names?(doc.names.length===1?'1 张图片':'已按文件名排序'):'PDF 共 '+doc.info.count+' 页'
 modal('核对原版试卷与扫描件',pickerFile()+`<div class="pair-heading"><span class="tile purple">${icon('file')}</span>
 <div class="source-name"><h4>${esc(label)}</h4><small>${summary}　·　扫描件共 ${doc.group.length} 页</small></div>
 ${btn('choosePDF','更换文件','','link')}</div><p id="pdfError" role="alert"></p>
 <div class="mapping-tools row"><label>方向</label><select id="rotation" aria-label="原版方向">${rotationOpts(doc.rotation)}</select>
 <label>配对方式</label><select id="pairStyle" aria-label="配对方式">${layouts.map(([k,v])=>opt(k,v,doc.layout)).join('')}</select>
 <div class="grow"></div><small id="matchNote"></small></div>
 <div id="sourcePairs"></div>`,'<small class="grow" id="pairHint"></small>'+btn('close','取消')+btn('linkPDF','对齐并查看','compare','primary','id="linkPDF"'),'source-map')
 drawPairs(doc)
 bindDrop(doc)
 $('.source-map').onchange=e=>{
  const field=e.target
  if(field.id==='uploadPDF')return
  doc.auto=false
  if(field.id==='pairStyle'){
   doc.layout=field.value
   initMapping(doc)
   drawPairs(doc)
  }else if(field.id==='rotation'){
   doc.rotation=Number(field.value)
   drawPairs(doc)
  }else if(field.dataset.row){
   const row=doc.rows[Number(field.dataset.row)]
   if(field.dataset.type==='number')row.number=Number(field.value)
   else row.half=field.value
   const el=field.closest('.pdf-pair')
   el.classList.toggle('skipped',!row.number)
   el.querySelector('.dest').innerHTML=previewThumb(doc,row)
   updateMapping(doc)
  }
 }
}
async function attachMapping(){
 const doc=pdfSession
 if(!doc?.file||doc.loading)return
 const mappings=doc.rows.filter(r=>r.number).map(r=>({id:r.page.id,number:r.number,half:r.half,rotation:doc.rotation,sha:r.page.body}))
 if(!mappings.length)return
 try{await perform('linkPDF',{id:doc.p.id,mappings,kind:doc.names?'images':'pdf'},doc.file)}
 catch(e){
  pdfSession=doc
  showMapping(doc)
  $('#pdfError').textContent=e.message
  $('.source-map .modbody').scrollTop=0
 }
}
async function afterSourceChange(kind,params,result){
 const detached=kind==='detach'
 const ids=params.mappings?.map(row=>row.id)||[current.id]
 if(!ids.includes(current.id))current=findPage(ids[0])||current
 const p=current
 if(route==='spark'&&p.questions){
  if(detached)compareChoices.delete(p.group)
  openEditor(p.id,true)
 }else if(inExam())openExam(p,focus)
 else if(route==='scan')resumePage(p)
 else go('papers')
 if(detached)return toast('已移除本页原版试卷，练习题面已切回重排卷')
 if(kind==='pdf')pdfDialog(p)
 else if(p.questions&&route!=='spark')openComparison(p)
 else if(!p.questions)pdfDialog(p)
 const uncertain=ids.map(findPage).filter(q=>q?.teacher&&!q.teacher.reliable)
 toast(uncertain.length?'请检查第 '+uncertain.map(q=>q.part).join('、')+' 页对齐位置，可手动框选':'已对齐 '+(result.linked||1)+' 页，请核对题目和选框')
}
async function handleSource(action,id){
 const doc=pdfSession
 switch(action){
  case 'sourcePage':if(id!==doc.p.id)pdfDialog(findPage(id));return
  case 'editMapping':doc.editing=true;return renderManager(doc)
  case 'cancelMapping':return pdfDialog(doc.p)
  case 'retryMapping':return refreshMapping(doc)
  case 'saveAlignment':return saveAlignment(doc)
  case 'choosePDF':return $('#uploadPDF').click()
  case 'linkPDF':return attachMapping()
  case 'removePdf':return modal('移除本页原版试卷？','<p>第 '+doc.p.part+' 页将恢复为重排题面。其他页、错题记录和原文件都会保留。</p>',btn('returnPDF','取消')+btn('detach','确认移除','','primary'),'small')
  default:return handleOriginalReview(action,id)
 }
}
