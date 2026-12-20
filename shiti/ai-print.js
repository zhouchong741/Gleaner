// Each question has its own SVG in the corrected, typeset page. A scan
// selection or an adopted PDF crop can be much larger than that SVG.
const aiPrintLayers=new WeakMap()
let aiPrintSequence=0
function aiPrintLayer(sheet,svg){
 const previous=aiPrintLayers.get(svg)
 const signature=svg.outerHTML
 if(previous?.signature===signature&&previous.layer.isConnected)return previous.layer.id
 // Keep the page's coordinate transform. Never replace a layer still used
 // by another preview or by a print job that is embedding its resources.
 const layer=sheet.cloneNode(false)
 layer.id='aiPrintQuestion'+(++aiPrintSequence)
 layer.append(svg.cloneNode(true))
 document.getElementById('art').append(layer)
 aiPrintLayers.set(svg,{signature,layer})
 return layer.id
}

function aiPrintWarning(q,box,svg){
 if(!svg)return '手动选区未匹配到独立题面，请检查是否有遗漏或空白。'
 const lines=Array.from(svg.querySelectorAll('text')).filter(t=>!t.closest('.origNum')).map(t=>t.textContent.trim())
 const text=[q.instruction,lines.join('')].join(' ')
 const figures=svg.querySelector('image,rect,path,circle,line,ellipse')
 if(!figures&&!lines.some(Boolean))return '题面缺少内容，请核对原卷。'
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

function aiPrintItem(page,box,showNumber=false){
 const index=page.questions?.findIndex(q=>q.id===box.id)??-1
 const question=page.questions?.[index]
 const sheet=document.getElementById((showNumber?'blankSheet':'unnumbered')+page.id)
 if(!sheet)throw Error('AI 题面尚未加载，请重新打开试卷。')
 // The page also has sibling text nodes for section instructions. Only
 // direct SVG children correspond to the ordered recognition results.
 const svg=question&&sheet.querySelectorAll(':scope > svg')[index]
 if(question&&!svg)throw Error('未找到对应的 AI 题面，请重新打开试卷。')
 const reviewNote=aiPrintWarning(question,box,svg)
 const item={...box,pid:page.id,part:page.part,
  title:question?.topic||question?.title||'手动选区',
  instruction:question?.instruction||'',needsReview:!!reviewNote,reviewNote,
  printLayer:svg?aiPrintLayer(sheet,svg):sheet.id}
 // Unmatched manual selections keep their rectangle or lasso. Matched
 // ones print the complete independent question, including its table.
 if(question){
  const {x,y,w,h}=question
  const height=h*(Number(svg.dataset.heightRatio)||1)
  Object.assign(item,{x,y:Math.max(0,y+h-height),w,h:height})
  delete item.poly
 }
 return item
}
