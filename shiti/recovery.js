// A damaged archive opens a read-only screen. All restores create independent
// libraries. The native host alone can switch after the user's second approval.
let recoveryMode=false
function openRecovery(){
 recoveryMode=true
 $('#app').classList.add('recovery')
 $('#view').innerHTML=`<section class="panel"><h2>恢复本机资料</h2>
 <p>无法读取当前资料索引。已暂停写入和自动备份，原目录保留。</p>
 <p class="helper">可用本机索引历史和现有原件生成独立副本，也可以选择另一份完整资料库。</p>
 <div class="actions">${btn('localHistory','查看本机历史','clock','primary')}${btn('storageSwitch','选择其他资料库')}${btn('storageReveal','打开原目录')}</div></section>`
 desktopSend('recoveryReady')
}
async function showHistory(){
 await flush()
 const versions=await request('localHistory')
 const rows=versions.map(v=>`<button type="button" class="backup-version" data-do="chooseIndex:${v.id}">
 <span><strong>${esc(new Date(v.time).toLocaleString('zh-CN',{hour12:false}))}</strong>
 <small>版本 ${v.rev} · ${v.wrong} 道已收录错题</small></span><span>恢复… ${icon('next',15)}</span></button>`).join('')
 modal('本机索引历史',`<p>最近 5 次保存的校对、笔记与复习记录。恢复时会复制当前图片并核对所选记录，无法找回缺失的原件。</p>
 <div class="block">${rows||'<p>暂无可用版本，请选择完整的资料库备份。</p>'}</div>`,btn('close','关闭'),'backup-history')
}
function chooseIndex(id){
 const label=$('[data-do="chooseIndex:'+id+'"] strong')?.textContent
 if(!label)return
 modal('恢复到独立目录？',`<p>使用 ${esc(label)} 的索引和当前试卷文件生成副本。较新的校对、笔记和删除操作仅保留在原库，请核对后再切换。</p>
 <p class="helper">需要约一份资料库的可用空间。副本默认暂停自动备份。</p>`,
 btn('localHistory','返回')+btn('restoreIndex:'+id,'创建恢复副本','','primary'),'small')
}
async function restoreIndex(id){
 if(busy||!$('[data-do="restoreIndex:'+id+'"]'))return
 busy=true
 try{
  await flush()
  modal('正在恢复本机资料','<p role="status">正在复制原件并核对记录，请保持磁盘连接。</p>')
  const copy=await request('restoreIndex',{id})
  modal('已生成独立副本',`<p>当前资料库未更改。可切换到副本核对试卷、错题和笔记。</p><p class="helper">${esc(copy.path)}</p>`,
   btn('close','暂不切换')+btn('useIndex:'+copy.key,'切换资料库','','primary'))
 }finally{busy=false}
}

// Nothing is decoded during startup. Only an explicit preview reads the image.
let unfinishedScans=[]
function scanNotice(){
 const count=unfinishedScans.filter(s=>!s.trashed).length
 const trash=unfinishedScans.length-count
 if(!count&&!(trash&&route==='papers'))return ''
 return `<div class="notice scan-notice" role="status">${icon('scan',16)}
 <span>${count?'有 '+count+' 页扫描或导入尚未完成，原图保留在本机。':'扫描废纸篓中有 '+trash+' 页原图。'}</span>
 ${count?btn('scanInbox','未完成扫描','','link'):''}
 ${trash&&route==='papers'?btn('scanInbox:trash','扫描废纸篓','','link'):''}</div>`
}
function scanInbox(trash=false){
 const rows=unfinishedScans.filter(s=>s.trashed===trash).sort((a,b)=>b.created.localeCompare(a.created))
 const list=rows.map(s=>`<article class="deleted-paper">
  <div><h4>${esc(s.title)} · 原定第 ${s.part} 页</h4><small>${esc(s.subject)} · ${esc(s.created.slice(0,16).replace('T',' '))}</small></div>
  <div class="scan-recovery-actions">${trash?btn('returnScan:'+s.id,'移回待处理','reset','soft'):
  btn('discardScan:'+s.id,'移入废纸篓','','link')+btn('scanPreview:'+s.id,'预览原图','eye','soft')}</div></article>`).join('')
 modal(trash?'扫描废纸篓':'未完成扫描',list+'<p class="helper">这里仅列出未完成的原图。移入扫描废纸篓后仍可从试卷管理找回，不会删除文件。</p>',
  btn('storageReveal','打开资料目录','','link')+btn('close','关闭'),'deleted-dialog')
}
async function changeScanTrash(id,trashed){
 if(busy)return
 busy=true
 try{
  await flush()
  await request('trashScan',{id,trashed})
  await reloadLibrary()
  closeDialog();render()
  if(!trashed)scanInbox()
  else toast('原图已保留在试卷管理的扫描废纸篓')
 }finally{busy=false}
}
async function previewScan(id){
 const scan=unfinishedScans.find(s=>s.id===id&&!s.trashed)
 if(!scan)return
 modal('预览原图','<p id="readingScan" role="status">正在本机读取并检查原图…</p>')
 const waiting=$('#readingScan')
 let info
 try{info=await request('previewScan',{id})}
 catch(e){
  if(waiting.isConnected)modal('无法预览原图',`<p>${esc(e.message)}</p>`,btn('scanInbox','返回')+btn('storageReveal','打开资料目录'))
  return
 }
 if(!waiting.isConnected)return
 const groups=examGroups().filter(pages=>pages[0].id===pages[0].group)
 const options=groups.map(pages=>{
  const first=pages[0],next=pages.at(-1).part+1
  return opt(first.group,esc(first.title+' · '+first.date+' · 追加为第 '+next+' 页'),scan.group)
 }).join('')
 const dup=info.duplicate
 const confirm=dup?`<label class="agree"><input type="checkbox" id="keepDuplicate">与「${esc(dup.title)}」第 ${dup.part} 页原图相同，仍要保留一份</label>`:''
 modal('找回扫描原图',`<img class="scan-recovery-preview" alt="未完成的扫描原图" src="${info.image}">
  <small>${info.dimensions.join(' × ')} 像素 · 仅在本机预览</small>
  <label class="control block">保存到<select id="recoverGroup">${opt('','新建试卷 · '+esc(scan.title)+' · 第 1 页',scan.group)}${options}</select></label>
  <p class="helper">加入已有试卷时追加到末尾。找回后可继续裁切和校对，不会自动调用 AI。</p>${confirm}`,
  btn('scanInbox','返回')+btn('recoverScan:'+id,'找回并继续处理','','primary','id="confirmScan"'+(dup?' disabled':'')))
 const button=$('#confirmScan')
 button.version=info.version
 if(dup)$('#keepDuplicate').onchange=e=>{button.disabled=!e.target.checked}
}
function recoverScan(id){
 const button=$('#confirmScan')
 if(!button||button.disabled||button.dataset.do!=='recoverScan:'+id)return
 const group=$('#recoverGroup').value||null
 const part=group?examPages(findPage(group)).at(-1).part+1:1
 return perform('recoverScan',{id,version:button.version,group,part,allowDuplicate:!!$('#keepDuplicate')?.checked})
}
