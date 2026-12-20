// Only trim a full-width auto crop when whole printed bands are isolated.
// Bands use thousandths of the original page height. Never trim through a
// substantial stroke, a table crossing the boundary or a partial column.
function originalPrintTrim(box,height,bands){
  if (box.w<720 || !height || !bands.length) return
  const unit=height/1000, top=box.y/unit, bottom=(box.y+box.h)/unit
  const rows=bands.filter(([a,b])=>b>top && a<bottom)
  if (!rows.length) return
  const sliver=Math.min(4,(bottom-top)*.07)
  if (rows.length>1 && rows[0][0]<top && rows[0][1]-top<=sliver && rows[1][0]-rows[0][1]>=10) rows.shift()
  if (rows.length>1 && rows.at(-1)[1]>bottom && bottom-rows.at(-1)[0]<=sliver && rows.at(-1)[0]-rows.at(-2)[1]>=10) rows.pop()
  const first=rows[0][0], last=rows.at(-1)[1]
  if (first<top || last>bottom || last-first<10) return
  const y=Math.max(top,first-6)*unit
  return {y,h:Math.min(bottom,last+6)*unit-y}
}

// A4 preview and print share a coordinate system. Only the crop rectangles
// are in the editor's 900-unit coordinate system, never the page decorations.
function originalSheets(items, options = {}) {
  if (!items.length) return '<div class="sheets"><div class="sheet-empty">暂无可打印的题目</div></div>'
  const width = 980, height = 1386, margin = 56, top = 112, bottom = 1290
  const usable = width - 2 * margin, gutter = 44, column = (usable - gutter) / 2
  // One shared gap between rows. No writing area is implied by a tall diagram.
  const writing = Number.isFinite(options.space) ? Math.max(0,Math.min(150,options.space)) : 0
  const auto = options.quizSheet && !writing
  const body = bottom - top, gap = auto ? 18 : 24
  const ink = '#202636', muted = '#5e6779'
  const clean = s => String(s ?? '').replace(/\s+/g,' ').trim()
  const text = (x,y,size,value,weight=400,fill=ink,anchor='start',sourceLabel=false) =>
    `<text${sourceLabel?' data-source-label=""':''} x="${x}" y="${y}" text-anchor="${anchor}" font-size="${size}" font-weight="${weight}" fill="${fill}">${esc(String(value))}</text>`
  const units = c => options.quizSheet && /[mw]/.test(c) ? 1.04 : /[0-9a-z .,:()]/.test(c) ? .64 : 1.04
  const length = s => Array.from(s).reduce((sum,c)=>sum+units(c),0)
  function wrap(s,limit) {
    const lines = []
    let line = '', size = 0
    for (const c of s) {
      if (size+units(c)>limit) {
        lines.push(line.trim())
        line = ''
        size = 0
      }
      line += c
      size += units(c)
    }
    if (line.trim()) lines.push(line.trim())
    return lines
  }
  const entry = (item,index) => {
    const {pid,x,w} = item
    const {y,h} = item.printTrim || item
    if (typeof pid!=='string' || !/^[\w-]+$/.test(pid) ||
        ![x,y,w,h].every(Number.isFinite) || x<0 || y<0 || w<=0 || h<=0 || x+w>901)
      throw Error('原题选区无效，请核对第 '+(index+1)+' 题的范围。')
    const title = clean(item.title) || '原题练习'
    const instruction = clean(item.instruction)
    const origin = Number.isInteger(item.part) && item.part>0 ? '原卷第 '+item.part+' 页' : '原卷'
    // Review prompts are interactive controls and do not belong on a child's worksheet.
    const source = options.quizSheet ? (options.showNumber ? meta(item).title || origin : '') : origin
    return {box:{pid,x,y,w,h,poly:item.poly,printLayer:item.printLayer},number:index+1,title,source,
            instruction:instruction===title||/^请完成下列题目[。.]?$/.test(instruction)?'':instruction,
            compact:w<=column && h<=column*.45}
  }
  const all = items.map((item,i)=>{
    const alternate = options.quizSheet && options.alternatives?.[i]
    const variants = [entry(item,i)]
    if (alternate) variants.push(entry(alternate,i))
    // A small diagram may still have a prompt too long for a half-width cell.
    const compact = variants.every(q=>q.compact && (!options.quizSheet ||
      measure(q,column,false).head+writing+100<=body))
    return {variants,compact}
  })
  function measure(q,span,common) {
    const badge = Math.max(32,14+11*String(q.number).length)
    const titleX = badge+12
    const refSize = Math.min(16,(span-titleX-116)/Math.max(1,length(q.source)))
    const heads = wrap(q.title,(span-titleX-length(q.source)*refSize-16)/20)
    const notes = common ? [] : wrap(q.instruction,span/20)
    const labelH = 36+(heads.length-1)*28
    const head = labelH+notes.length*26
    return {q,span,badge,titleX,refSize,heads,notes,labelH,head}
  }
  function caption({q,span,badge,titleX,refSize,heads,notes,labelH}) {
    let content = `<rect x="0" y="0" width="${badge}" height="31" rx="7" fill="none" stroke="#647087" stroke-width="1.5"/>`
      + text(badge/2,22,18,q.number,600,ink,'middle')
    if (q.source) content += text(span,21,refSize,q.source,400,muted,'end',options.quizSheet)
    heads.forEach((s,k)=>content+=text(titleX,23+k*28,20,s,600))
    notes.forEach((s,k)=>content+=text(0,labelH+16+k*26,20,s))
    return content
  }
  const rows = []
  for (let i=0; i<all.length;) {
    const group = [all[i++]]
    if (group[0].compact && all[i]?.compact) group.push(all[i++])
    const pair = group.length===2, span = pair ? column : usable
    // A common prompt belongs to the entire row, not one of the two images.
    const variants = group.flatMap(cell=>cell.variants)
    const common = pair && variants.every(q=>q.instruction===variants[0].instruction) ? variants[0].instruction : ''
    const lines = wrap(common,usable/20)
    const lead = lines.length ? lines.length*26+6 : 0
    const cells = group.map(({variants})=>variants.map(q=>measure(q,span,common)))
    const sizes = cells.flat()
    const head = Math.max(...sizes.map(c=>c.head))
    // Keep normal text near its printed size and enlarge short, narrow crops.
    for (const cell of sizes) {
      if (!options.quizSheet) cell.head = head
      const available = body-lead-cell.head-writing
      if (available<100) throw Error('原题说明过长，请精简后再排版。')
      const b = cell.q.box
      cell.scale = Math.min(1.35-.37*b.w/900,span/b.w,available/b.h)
      cell.image = b.h*cell.scale
    }
    // Reserve the taller complete variant, not the tallest caption plus a
    // different image. For factor <= 1 this remains an upper bound for both.
    const image = Math.max(...sizes.map(c=>(c.head-head)+c.image))
    const fixed = lead+head+writing
    rows.push({fixed,image,draw(factor){
      let content = lines.map((s,k)=>text(0,22+k*26,20,s,500)).join('')
      for (const [j,variants] of cells.entries()) {
        const {q,head,scale} = variants[0]
        const b = q.box
        const w = b.w*scale*factor, h = b.h*scale*factor
        const inset = options.quizSheet ? 0 : pair || w>span*.7 ? (span-w)/2 : 42
        const frameHeight = Math.max(...variants.map(c=>c.head+c.image*factor))
        const frame = options.quizSheet ? ` data-frame-height="${frameHeight}"` : ''
        const y = options.quizSheet ? head+(frameHeight-head-h)/2 : head
        content += `<g data-question="${q.number}" data-span="${span}"${frame} transform="translate(${j*(span+gutter)} ${lead})">${caption(variants[0])}
          <svg class="sheet-figure" x="${inset}" y="${y}" width="${w}" height="${h}">${crop(b,true,false,b.printLayer||'teacherSheet'+b.pid)}</svg>
        </g>`
      }
      if (pair) content += `<path d="M${usable/2} ${lead}V${fixed+image*factor-5}" stroke="#d6dae2" stroke-dasharray="4 6"/>`
      return content
    }})
  }

  // Preserve reading order, writing space, captions and whole crops. Only
  // reduce image size if that saves a page, and only on the pages that need it.
  function paginate(floor,tight=false) {
    const pages = []
    // When the second version would force a nearly empty extra sheet, use
    // some of the header/footer space before shrinking any image past 85%.
    const room = tight ? body+60 : body, spacing = tight ? 16 : gap
    let page
    for (const row of rows) {
      if (!page || page.fixed+spacing+row.fixed+(page.image+row.image)*floor>room+.001) {
        page={rows:[],fixed:0,image:0,room,spacing,tight}
        pages.push(page)
      }
      page.fixed+=row.fixed+(page.rows.length?spacing:0)
      page.image+=row.image
      page.rows.push(row)
    }
    return pages
  }
  let plan = paginate(1)
  if (auto && plan.length>1) {
    for (const tight of [false,true]) for (const floor of [1,.95,.9,.85]) {
      const candidate=paginate(floor,tight)
      if(candidate.length<plan.length)plan=candidate
    }
  }
  const title = clean(options.title) || '错题重练'
  function header() {
    if (!options.quizSheet) {
      const titleSize = Math.min(33,(usable-150)/Math.max(1,length(title)))
      return text(margin,69,titleSize,title,650)+text(width-margin,68,19,'共 '+all.length+' 题',500,muted,'end')
    }
    const name = '姓名　'+(clean(options.name)||'____________')
    const date = '日期　'+(clean(options.date)||'____________')
    const side = Math.min(210,Math.max(length(name),length(date))*16)
    const titleSize = Math.min(33,(usable-2*(side+20))/Math.max(1,length(title)))
    return text(margin,68,Math.min(16,side/length(name)),name,400,muted)
      + text(width/2,69,titleSize,title,650,ink,'middle')
      + text(width-margin,68,Math.min(16,side/length(date)),date,400,muted,'end')
  }
  const heading = header()
  const label = options.quizSheet?'错题重练':options.practice?'错题练习':'原题练习'
  const pages = plan.map(page => (number,total) => {
    const factor = Math.min(1,(page.room-page.fixed)/page.image)
    const start = page.tight ? top-30 : top
    const footer = page.tight ? 1354 : 1344
    let y=start,content=''
    for(const row of page.rows){
      const divider = y===start ? '' : `<path d="M0 ${-page.spacing/2}H${usable}" stroke="#c7cdd8" stroke-dasharray="4 5"/>`
      content+=`<g transform="translate(${margin} ${y})">${divider}${row.draw(factor)}</g>`
      y+=row.fixed+row.image*factor+page.spacing
    }
    return `<article class="sheet-page" aria-label="${label}第 ${number} 页">
      <svg class="sheet-paper" xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}">
        ${page.tight?`<g transform="translate(0 -16)">${heading}</g>`:heading}
        <path d="M${margin} ${page.tight?68:92}H${width-margin}" stroke="#525c70" stroke-width="2"/>
        ${content}
        <path d="M${margin} ${page.tight?1332:1310}H${width-margin}" stroke="#b6bdca"/>
        ${text(margin,footer,16,'拾题　/　'+label,400,muted)}
        ${options.quizSheet?text(width/2,footer,16,'共 '+all.length+' 题',400,muted,'middle'):''}
        ${text(width-margin,footer,16,'第 '+number+' 页　共 '+total+' 页',400,muted,'end')}
      </svg></article>`
  })
  return sheets(items,options,pages)
}
