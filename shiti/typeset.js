// A page plan is a read-only derivative of the local scan and its blank master.
// Always start from the saved logical text fields, even after reflow or edits.
const typeRequests=new WeakMap()
const typeMeasure=document.createElement('canvas').getContext('2d')
const faceNames={'Kaiti SC':'楷体','Songti SC':'宋体',STFangsong:'仿宋','Heiti SC':'黑体','Yuanti SC':'圆体',
 SimSong:'简宋','Times New Roman':'Times New Roman',Arial:'Arial'}
const compactText=value=>value.replace(/\s+/gu,'')
const typeStamp=page=>JSON.stringify([page.body,page.teacher?.version,
 draft(page).map(b=>[b.id,b.x,b.y,b.w,b.h,!!b.poly])])

function prepareTypography(page){
 if(!page?.questions)return
 const stamp=typeStamp(page),cached=typeRequests.get(page)
 if(cached?.stamp===stamp&&(!cached.retryAt||Date.now()<cached.retryAt))return cached.pending
 if(cached&&page.typeset){
  delete page.typeset
  delete page.faces
  applyPageText(document,page)
 }
 const task={stamp}
 typeRequests.set(page,task)
 task.pending=(async()=>{
  try{
   await flush()
   if(findPage(page.id)!==page||typeRequests.get(page)!==task)return
   const plan=await request('typeset/'+page.id)
   if(findPage(page.id)!==page||typeRequests.get(page)!==task||
      plan.body!==page.body||(plan.version??null)!==(page.teacher?.version??null)||stamp!==typeStamp(page))return
   page.typeset=plan
   refreshTypeGroup(page)
  }catch{
   // Legacy or incomplete imports must still be editable and printable.
   task.retryAt=Date.now()+15000
  }finally{task.pending=null}
 })()
 return task.pending
}

function refreshTypeGroup(page){
 const group=ready().filter(p=>p.group===page.group&&p.typeset)
 // Sparse pages may only contain diagrams. Use a consistent measured family
 // from the same exam when there is no reliable sample on this page.
 function consensus(kind){
  const values=new Set(group.map(p=>p.typeset.fonts[kind]).filter(Boolean))
  return values.size===1?[...values][0]:null
 }
 const han=consensus('han'),digits=consensus('digits')
 for(const p of group){
  const faces={han:p.typeset.fonts.han||han||'Songti SC',digits:p.typeset.fonts.digits||digits,
   defaultHan:!p.typeset.fonts.han&&!han}
  if(page!==p&&p.faces?.han===faces.han&&p.faces?.digits===faces.digits&&p.faces?.defaultHan===faces.defaultHan)continue
  p.faces=faces
  applyPageText(document,p)
  const doc=p===current?$('#editor')?.contentDocument:null
  if(doc?.getElementById('blankSheet'))applyPageText(doc,p)
 }
}

function correctedSheet(page){
 const base=page.original.cloneNode(true)
 const svgs=base.querySelectorAll(':scope > svg')
 page.questions.forEach(({id},i)=>{
  const fix=data.corrections[page.id+':'+id]
  if(!fix||!svgs[i])return
  const nodes=Array.from(svgs[i].querySelectorAll('text')).filter(t=>!t.closest('.origNum'))
  nodes.forEach((t,j)=>t.textContent=fix.lines[j]??t.textContent)
 })
 return base
}

function applyPageText(doc,p){
 const main=doc===document, sheet=doc.getElementById('blankSheet'+(main?p.id:''))
 if(!sheet||!p.original)return
 const base=correctedSheet(p)
 displayTypography(base,p)
 sheet.replaceChildren(...base.childNodes)
 if(main){
  const clean=document.getElementById('unnumbered'+p.id)
  const copy=sheet.cloneNode(true)
  copy.querySelectorAll('.origNum').forEach(e=>e.remove())
  clean.replaceChildren(...copy.childNodes)
 }
}

function typeNode(parent,name,attrs,text){
 const el=parent.ownerDocument.createElementNS('http://www.w3.org/2000/svg',name)
 for(const [k,v] of Object.entries(attrs))el.setAttribute(k,String(v))
 if(text!=null)el.textContent=text
 parent.append(el)
 return el
}

function typeInfo(page){
 if(!page.faces)return typeRequests.get(page)?.pending?'正在匹配原卷字体…':'使用已有排版'
 const {han,digits}=page.faces
 const sample=(family,matched)=>faceNames[family]+(matched?'':'（默认）')
 return '中文 '+sample(han,!page.faces.defaultHan)+' · 数字 '+sample(digits||han,digits)
}

function typeFamily(name){
 if(windowsDesktop)name=({'Songti SC':'SimSun','Kaiti SC':'KaiTi',STFangsong:'FangSong','Heiti SC':'SimHei','Yuanti SC':'Microsoft YaHei',SimSong:'SimSun'})[name]||name
 return '"'+name+'","Songti SC",serif'
}

// A numeral face may itself cover Chinese (e.g. SimSong). A CSS fallback
// list alone would then silently override the separately chosen Han face.
function typeRuns(text,faces){
 return (text.match(/[0-9]+|[^0-9]+/gu)||[]).map(s=>({
  text:s,font:typeFamily(/^[0-9]/.test(s)&&faces.digits||faces.han)
 }))
}
function drawRuns(el,text,faces,size){
 el.replaceChildren()
 let width=0
 for(const run of typeRuns(text,faces)){
  typeMeasure.font=size+'px '+run.font
  width+=typeMeasure.measureText(run.text).width
  typeNode(el,'tspan',{'font-family':run.font},run.text)
 }
 return width
}

function drawFigure(parent,fig){
 typeNode(parent,'image',{x:fig.x,y:fig.y,width:fig.w,height:fig.h,
  'data-ai-figure':'',href:'data:image/png;base64,'+fig.png})
}

// Only server-derived, cropped master illustrations are allowed inside an
// AI print layer. No arbitrary embedded image from a saved SVG is accepted.
function knownFigure(src){
 const prefix='data:image/png;base64,'
 if(!src.startsWith(prefix))return false
 const png=src.slice(prefix.length)
 return ready().some(p=>p.typeset?.clean&&p.typeset.questions.some(q=>
   q.shared?.png===png||q.figures.some(f=>f.png===png)))
}

function positionedLines(parent,characters,plan,faces){
 let i=0
 for(const row of plan.rows){
  const g=typeNode(parent,'g',{class:'ai-line'})
  for(const x of row.centers){
   const ch=characters[i++]
   const face=/^[0-9]$/.test(ch)?faces.digits||faces.han:faces.han
   const small=/[，。、；：,.;:]/.test(ch)
   const size=Math.min(row.size,plan.height*.94)
   const family=typeFamily(face)
   typeMeasure.font=size+'px '+family
   const m=typeMeasure.measureText(ch)
   const center=row.y+row.h/2+(small?size*.27:0)
   // Centre the visible ink inside its original cell without stretching it.
   const left=Math.max(m.actualBoundingBoxLeft,Math.min(
    plan.width-m.actualBoundingBoxRight,x+(m.actualBoundingBoxLeft-m.actualBoundingBoxRight)/2))
   const baseline=Math.max(m.actualBoundingBoxAscent,Math.min(plan.height-m.actualBoundingBoxDescent,
    center+(m.actualBoundingBoxAscent-m.actualBoundingBoxDescent)/2))
   typeNode(g,'text',{x:left.toFixed(2),y:baseline.toFixed(2),'font-family':family,'font-size':size},ch)
  }
 }
}

// When a line cannot be located or an edit changes its length, keep all the
// corrected words. Prefer additional lines over squeezing glyphs horizontally.
function flowLines(parent,lines,plan,faces){
 const x=Math.min(plan.base*1.9,plan.width*.12),width=plan.width-x-2
 const size=Math.min(plan.base,plan.height*.82)
 let y=0
 for(const text of lines){
  let line='',used=0
  const emit=()=>{
   const container=typeNode(parent,'g',{class:'ai-line'})
   const t=typeNode(container,'text',{x,y:y+size,'font-size':size})
   t.setAttributeNS('http://www.w3.org/XML/1998/namespace','xml:space','preserve')
   drawRuns(t,line,faces,size)
   y+=size*1.24;line='';used=0
  }
  for(const run of typeRuns(text,faces)){
   for(const ch of run.text){
    typeMeasure.font=size+'px '+run.font
    const advance=typeMeasure.measureText(ch).width
    if(line&&used+advance>width)emit()
    line+=ch;used+=advance
   }
  }
  if(line)emit()
 }
 return y
}

function renderQuestion(svg,plan,faces){
 svg.dataset.hanFont=faces.han
 svg.dataset.digitFont=faces.digits||faces.han
 const font=typeFamily(faces.digits||faces.han)
 const num=svg.querySelector('.origNum')
 if(num)num.setAttribute('font-family',font)
 if(!plan){
  // Keep the original vector table, rules and comparison circles intact.
  for(const t of svg.querySelectorAll('text')){
   const len=Number(t.getAttribute('textLength')),size=Number(t.getAttribute('font-size'))
   const natural=drawRuns(t,t.textContent,faces,size||16)
   if(!len||!size)continue
   if(natural>len)t.setAttribute('font-size',size*len/natural)
   t.removeAttribute('textLength');t.removeAttribute('lengthAdjust')
  }
  return
 }
 const lines=Array.from(svg.querySelectorAll('text')).filter(t=>!t.closest('.origNum')).map(t=>t.textContent)
 const chars=Array.from(compactText(lines.join('')))
 if(!chars.length||svg.querySelector('path,rect,circle,ellipse,image'))return
 const positioned=plan.rows.length&&chars.length===Array.from(plan.content).length
 const view=svg.viewBox.baseVal
 if(!view.width||!view.height)return
 const group=typeNode(svg,'g',{fill:'#171921'})
 const offset=plan.shared?plan.shared.h*plan.width/plan.shared.w+plan.base*.15:0
 if(plan.shared){
  const top=typeNode(group,'g',{transform:'scale('+(plan.width/plan.shared.w)+')'})
  drawFigure(top,plan.shared)
 }
 const block=typeNode(group,'g',{transform:'translate(0 '+offset+')'})
 let height=plan.height
 if(positioned){
  positionedLines(block,chars,plan,faces)
  for(const fig of plan.figures)drawFigure(block,fig)
 }else{
  const visible=lines.filter((s,i)=>compactText(s)!==plan.captions[i])
  const used=flowLines(block,visible,plan,faces)
  height=used
  if(plan.figures.length){
   const top=Math.min(...plan.figures.map(f=>f.y))
   const bottom=Math.max(...plan.figures.map(f=>f.y+f.h))
   const pictures=typeNode(block,'g',{transform:'translate(0 '+(used-top)+')'})
   for(const fig of plan.figures)drawFigure(pictures,fig)
   height+=bottom-top
  }
 }
 height+=offset
 // A shared picture occupies the space *above* a subquestion. Include it in
 // that question's printable bounds instead of shrinking both into one line.
 if(offset){
  const originalHeight=view.height
  const extra=Math.max(0,Math.min(svg.y.baseVal.value,offset*view.width/plan.width))
  svg.setAttribute('y',svg.y.baseVal.value-extra)
  svg.setAttribute('height',originalHeight+extra)
  svg.setAttribute('viewBox','0 0 '+view.width+' '+(originalHeight+extra))
  svg.dataset.heightRatio=(originalHeight+extra)/originalHeight
 }
 const scale=Math.min(view.width/plan.width,view.height/height)
 const tx=(view.width-plan.width*scale)/2,ty=(view.height-height*scale)/2
 group.setAttribute('transform','translate('+tx+' '+ty+') scale('+scale+')')
 if(num){
  const size=Math.min(plan.base,plan.width*.05)
  const t=num.querySelector('text')
  t.removeAttribute('textLength');t.removeAttribute('lengthAdjust')
  t.setAttribute('x',0);t.setAttribute('y',positioned?plan.rows[0].y+plan.rows[0].h*.84:size)
  t.setAttribute('font-size',size)
  block.append(num)
 }
 svg.replaceChildren(group)
}

function displayTypography(base,page){
 if(!page.typeset||!page.faces)return
 const plans=new Map(page.typeset.questions.map(q=>[q.id,q]))
 base.querySelectorAll(':scope > svg').forEach((svg,i)=>{
  const q=page.questions[i]
  if(q)renderQuestion(svg,plans.get(q.id),page.faces)
 })
}
