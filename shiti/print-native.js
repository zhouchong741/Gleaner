// Both entry points use the same SVG pagination as the on-screen preview.
// The native print view receives a self-contained, script-free document.
let shitiPrintJob=null
function shitiFinishPrint(saved=false){
 shitiPrintJob=null
 $('#prints').replaceChildren()
 if(saved)toast('练习卷 PDF 已保存')
}
function shitiPrintPayload(){
 const job=shitiPrintJob
 if(!job?.html)throw Error('没有可打印的页面。')
 return job
}
// The print container is hidden, so use the sheet's own SVG units. Both
// layout engines place figures with nested, translation-only groups.
function checkFrame(figure){
 const paper=figure.closest('.sheet-paper')
 const frame=paper.viewBox.baseVal
 let x=Number(figure.getAttribute('x')),y=Number(figure.getAttribute('y'))
 const w=Number(figure.getAttribute('width')),h=Number(figure.getAttribute('height'))
 for(let g=figure.parentElement;g!==paper;g=g.parentElement){
  const transform=g.transform?.baseVal
  if(!transform?.numberOfItems)continue
  const offset=transform.getItem(0).matrix
  x+=offset.e
  y+=offset.f
 }
 if(![x,y,w,h].every(Number.isFinite)||w<=0||h<=0||x< -1||y< -1||
     x+w>frame.width+1||y+h>frame.height+1)throw Error('题面超出纸张范围，请检查选区和卷面设置。')
}
async function printImage(img){
 const href=img.getAttribute('href')||''
 let encoded=href
 if(!(img.hasAttribute('data-ai-figure')&&knownFigure(href))){
  const src=new URL(href,location.href)
  if(src.origin!==location.origin||!src.pathname.endsWith('/aligned.png'))throw Error('原卷图片地址无效。')
  const response=await fetch(src,{cache:'no-store'}).catch(()=>null)
  if(!response?.ok)throw Error('无法读取已对齐的原卷，请重新关联原卷。')
  const blob=await response.blob()
  if(blob.type!=='image/png')throw Error('原卷图片格式错误。')
  encoded=await new Promise((resolve,reject)=>{
   const r=new FileReader()
   r.onload=()=>resolve(r.result)
   r.onerror=()=>reject(Error('读取原卷失败。'))
   r.readAsDataURL(blob)
  })
  img.setAttribute('href',encoded)
 }
 const test=new Image()
 test.src=encoded
 try{await test.decode()}catch{throw Error('图片无法显示，请检查原卷或切换题面。')}
}
async function shitiPreparePrint(boxes,options,pdf){
 if(!boxes.length){toast('请先选择题目');return}
 if(shitiPrintJob){toast('正在准备打印，请稍候');return}
 if(!window.webkit?.messageHandlers?.shiti){
  $('#prints').innerHTML=printMarkup(boxes,options)
  window.print()
  return
 }
 shitiPrintJob={}
 const notice=setTimeout(()=>toast(pdf?'正在生成练习卷 PDF…':'正在准备打印…'),500)
 try{
  const hidden=$('#prints')
  hidden.innerHTML=printMarkup(boxes,options)
  const count=hidden.querySelectorAll('.sheet-page').length
  if(!count)throw Error('没有可打印的题目。')
  const layers=new Map()
  const pages=[...hidden.querySelectorAll('.sheet-page')]
  const figures=[...hidden.querySelectorAll('.sheet-figure')]
  if(figures.length!==boxes.length)throw Error('题目数量和排版结果不一致，请返回预览检查。')
  for(const [i,figure] of figures.entries()){
   const page=pages.indexOf(figure.closest('.sheet-page'))+1
   const where='练习卷第 '+page+' 页 · 第 '+(i+1)+' 题'
   try{
    checkFrame(figure)
    const id=figure.querySelector('use')?.getAttribute('href')?.slice(1)
    const layer=document.getElementById(id)
    if(!layer||!$('#art').contains(layer))throw Error('题目图层未加载，请重新打开试卷。')
    if(!layers.has(id))layers.set(id,{copy:layer.cloneNode(true),where})
   }catch(e){throw Error(where+'，'+e.message)}
  }
  // Copy all layers before the first await. Authenticated URLs never leave this window.
  const decoded=new Map()
  for(const {copy,where} of layers.values()){
   for(const img of copy.querySelectorAll('image')){
    const src=img.getAttribute('href')
    try{
     if(!decoded.has(src)){
      await printImage(img)
      decoded.set(src,img.getAttribute('href'))
     }else img.setAttribute('href',decoded.get(src))
    }catch(e){throw Error(where+'，'+e.message)}
   }
  }
  const defs=Array.from(layers.values(),item=>item.copy.outerHTML).join('')
  const html=`<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
   <meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline';img-src data:;base-uri 'none'">
   <style>
   *{box-sizing:border-box}html,body,article{margin:0;padding:0;background:white}
   body{width:980px;font-family:"Hiragino Sans GB","Heiti SC","Songti SC",sans-serif}
   .sheet-page,.sheet-paper{display:block;width:980px;height:1386px;overflow:hidden}
   .sheet-figure>svg{display:block;width:100%;height:100%;overflow:hidden}
   </style></head><body><svg style="position:absolute" width="0" height="0"><defs>${defs}</defs></svg>${hidden.innerHTML}</body></html>`
  shitiPrintJob={html,count,title:String(options.title||'错题重练')}
  window.webkit.messageHandlers.shiti.postMessage({action:'print',pdf:!!pdf})
 }catch(error){shitiFinishPrint();showError(error)}
 finally{clearTimeout(notice)}
}
function shitiPrintEditor(boxes,teacher,pdf=false){
 const copy=boxes.map(b=>({...b,pid:current.id}))
 const options={...sheetDefaults(),title:current.title+' · 错题重练',showNumber:true,answers:false}
 const p=current
 return withSources([p],()=>{
  const rows=mixRows(copy)
  changeMix(rows,teacher?'original':'ai',null)
  return outputPlan(composePlan(rows,p,options),pdf)
 }).catch(showError)
}
function shitiPrint(pdf=false){
 // Never let a keyboard shortcut target a worksheet underneath a dialog.
 const dialog=$('.dialog')
 if(dialog){
  const button=dialog.querySelector(pdf?'.modfoot .output-pdf':'.modfoot .output-print')
  if(!button||button.disabled)return toast('当前窗口没有可输出的题目')
  return button.click()
 }
 if(route==='spark'&&current?.questions){
  const frame=$('#editor')?.contentDocument
  if(frame?.querySelector('dialog[open]')){
   const button=frame.querySelector('#preview[open] '+(pdf?'#savePdf':'#print'))
   if(button&&!button.disabled)button.click()
   else toast('请先关闭本页对话框')
   return
  }
  return printExam(current,pdf)
 }
 if(inExam())return printExam(findPage(focus.page),pdf)
 if(route==='book')return printBook(pdf)
 if(route==='papers'){
  const cards=$$('#papersList [data-exam]')
  if(cards.length===1)return printExam(findPage(cards[0].dataset.exam),pdf)
  return toast('请在要输出的那份试卷旁选择导出或打印')
 }
 if(route!=='quiz'||!quiz){go('quiz');toast('请确认选题和排版后再打印');return}
 if($('.loading-sources'))return toast('正在读取本机原题，请稍候')
 return outputPlan(quizPlan,pdf)
}
