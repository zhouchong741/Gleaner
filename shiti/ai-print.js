// Each question has its own SVG in the corrected, typeset page. A scan
// selection or an adopted PDF crop can be much larger than that SVG.
const aiPrintLayers=new WeakMap()
let aiPrintSequence=0
function aiPrintLayer(sheet,svgs,parts){
 // Two selections can start on the same child but end on different ones.
 const key=JSON.stringify(parts.map(q=>q.id))
 const variants=aiPrintLayers.get(svgs[0])||new Map()
 const previous=variants.get(key)
 const signature=svgs.map(svg=>svg.outerHTML).join('')
 if(previous?.signature===signature&&previous.layer.isConnected)return previous.layer.id
 // Keep the page's coordinate transform. Never replace a layer still used
 // by another preview or by a print job that is embedding its resources.
 const layer=sheet.cloneNode(false)
 layer.id='aiPrintQuestion'+(++aiPrintSequence)
 for(const [i,svg] of svgs.entries()){
  const copy=svg.cloneNode(true)
  if(parts.length){
   // Preserve the individual prompt verbatim. Give each part a local
   // number in the existing number slot, independent of the page heading.
   const number=copy.querySelector('.origNum text')
   if(number){
    const prompt=Array.from(copy.querySelectorAll('text')).filter(t=>!t.closest('.origNum'))
     .map(t=>t.textContent).join('').trim()
    if(/^[（(]\d+[)）]/.test(prompt))number.remove()
    else number.textContent=partLabel(parts[i])
   }
  }
  layer.append(copy)
 }
 document.getElementById('art').append(layer)
 variants.set(key,{signature,layer})
 aiPrintLayers.set(svgs[0],variants)
 return layer.id
}

const emptyPrompt='题面缺少内容，请核对原卷。'
function aiPrintWarning(q,box,svg){
 if(!svg)return '手动选区未匹配到独立题面，请检查是否有遗漏或空白。'
 const lines=Array.from(svg.querySelectorAll('text')).filter(t=>!t.closest('.origNum')).map(t=>t.textContent.trim())
 const text=[q.instruction,lines.join('')].join(' ')
 const figures=svg.querySelector('image,rect,path,circle,line,ellipse,polygon,polyline')
 if(!figures&&!lines.some(Boolean))return emptyPrompt
 if(/配图|图形|插图|面额|图示|图表/.test(q.doubt||''))return '识别时未能确认图中信息，请核对原卷。'
 if(!figures){
  if(/看图|如图|图中|下图|图示|图上|圈出|圈一圈|连一连/.test(text))return '这道题可能需要配图，请核对原卷。'
  if(lines.filter(line=>/^我.*\d/.test(line)).length>1)
   return '对话已转成文字，请核对人物和数据的对应关系。'
  // A large extra area in the student's selection may be common material
  // for several subquestions. Do not silently add their text or answers.
  if(box.h>q.h*1.6&&box.h-q.h>40)return '选区超出本小题，请核对共用图表或题干。'
 }
 return ''
}

// An unmatched crop can legitimately contain a section heading. Only block
// it when neither a question nor any line of introductory text can overlap.
function manualHasContent(page,box,sheet){
 const {x,y,w,h}=box
 if(page.questions.some(q=>q.x<x+w&&q.x+q.w>x&&q.y<y+h&&q.y+q.h>y))return true
 const scale=sheet.transform.baseVal
 const factor=scale.numberOfItems?scale.getItem(0).matrix.d:1
 return [...sheet.children].some(node=>{
  if(node.localName==='svg')return false
  if(node.localName!=='text')return true
  const baseline=Number(node.getAttribute('y'))*factor
  const size=Number(node.getAttribute('font-size'))*factor
  return !size||baseline-size<y+h&&baseline+size>y
 })
}
function aiPrintItem(page,box,showNumber=false){
 const index=page.questions?.findIndex(q=>q.id===box.id)??-1
 const question=page.questions?.[index]
 const parts=selectedParts(page,box)
 const sheet=document.getElementById((showNumber||parts.length?'blankSheet':'unnumbered')+page.id)
 const where=page.title+' 第 '+page.part+' 页'
 if(!sheet)throw Error(where+'的 AI 题面尚未加载，请重新打开试卷。')
 // The page also has sibling text nodes for section instructions. Only
 // direct SVG children correspond to the ordered recognition results.
 const nodes=sheet.querySelectorAll(':scope > svg')
 const questions=parts.length?parts:question?[question]:[]
 const svgs=questions.map(q=>nodes[page.questions.indexOf(q)])
 if(svgs.some(svg=>!svg))throw Error(where+'未找到第 '+box.id+' 题的 AI 题面，请重新打开试卷。')
 const notes=questions.map((q,i)=>aiPrintWarning(q,parts.length?q:box,svgs[i]))
 const empty=notes.includes(emptyPrompt)||!questions.length&&!manualHasContent(page,box,sheet)
 const reviewNote=empty?emptyPrompt:notes.length?notes.find(Boolean):aiPrintWarning(null,box,null)
 const item={...box,pid:page.id,part:page.part,
  title:question?.topic||question?.title||'手动选区',
  instruction:questions[0]?.instruction||'',needsReview:!!reviewNote,reviewNote,empty,
  printLayer:svgs.length?aiPrintLayer(sheet,svgs,parts):sheet.id}
 // A grouped selection keeps its own bounds, including the shared figure
 // and writing space. Never copy the full page or adjoining exercises.
 if(question&&!parts.length){
  const {x,y,w,h}=question
  const height=h*(Number(svgs[0].dataset.heightRatio)||1)
  Object.assign(item,{x,y:Math.max(0,y+h-height),w,h:height})
  delete item.poly
 }
 return item
}
