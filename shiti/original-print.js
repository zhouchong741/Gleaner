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
  const text = (x,y,size,value,weight=400,fill=ink,anchor='start') =>
    `<text x="${x}" y="${y}" text-anchor="${anchor}" font-size="${size}" font-weight="${weight}" fill="${fill}">${esc(String(value))}</text>`
  const units = c => /[0-9a-z .,:()]/.test(c) ? .64 : 1.04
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
    const ref = options.quizSheet ? (options.showNumber ? meta(item).title || origin : '') : origin
    const source = [item.needsReview?'请核对题面':'',ref].filter(Boolean).join(' · ')
    return {box:{pid,x,y,w,h,poly:item.poly,printLayer:item.printLayer},number:index+1,title,source,
            instruction:instruction===title||/^请完成下列题目[。.]?$/.test(instruction)?'':instruction,
            compact:w<=column && h<=column*.45}
  }
  const all = items.map(entry)
  const rows = []
  for (let i=0; i<all.length;) {
    const group = [all[i++]]
    if (group[0].compact && all[i]?.compact) group.push(all[i++])
    const pair = group.length===2, span = pair ? column : usable
    // A common prompt belongs to the entire row, not one of the two images.
    const common = pair && group[0].instruction===group[1].instruction ? group[0].instruction : ''
    const lines = wrap(common,usable/20)
    const lead = lines.length ? lines.length*26+6 : 0
    const cells = group.map((q,j)=>{
      const badge = Math.max(32,14+11*String(q.number).length)
      const titleX = badge+12
      const refSize = Math.min(16,(span-titleX-116)/Math.max(1,length(q.source)))
      const heads = wrap(q.title,(span-titleX-length(q.source)*refSize-16)/20)
      const notes = common ? [] : wrap(q.instruction,span/20)
      let content = `<rect x="0" y="0" width="${badge}" height="31" rx="7" fill="none" stroke="#647087" stroke-width="1.5"/>`
        + text(badge/2,22,18,q.number,600,ink,'middle')
        + (q.source ? text(span,21,refSize,q.source,400,muted,'end') : '')
      heads.forEach((s,k)=>content+=text(titleX,23+k*28,20,s,600))
      const labelH = 36+(heads.length-1)*28
      notes.forEach((s,k)=>content+=text(0,labelH+16+k*26,20,s))
      return {q,content,offset:j*(span+gutter),head:labelH+notes.length*26}
    })
    const head = Math.max(...cells.map(c=>c.head))
    // Keep normal text near its printed size and enlarge short, narrow crops.
    const available = body-lead-head-writing
    if (available<100) throw Error('原题说明过长，请精简后再排版。')
    for (const cell of cells) {
      const b = cell.q.box
      cell.scale = Math.min(1.35-.37*b.w/900,span/b.w,available/b.h)
    }
    const image = Math.max(...cells.map(cell=>cell.q.box.h*cell.scale))
    const fixed = lead+head+writing
    rows.push({fixed,image,draw(factor){
      let content = lines.map((s,k)=>text(0,22+k*26,20,s,500)).join('')
      for (const {q,offset,content:label,scale} of cells) {
        const b = q.box
        const w = b.w*scale*factor, h = b.h*scale*factor
        const inset = pair || w>span*.7 ? (span-w)/2 : 42
        content += `<g data-question="${q.number}" data-span="${span}" transform="translate(${offset} ${lead})">${label}
          <svg class="sheet-figure" x="${inset}" y="${head}" width="${w}" height="${h}">${crop(b,true,false,b.printLayer||'teacherSheet'+b.pid)}</svg>
        </g>`
      }
      if (pair) content += `<path d="M${usable/2} ${lead}V${fixed+image*factor-5}" stroke="#d6dae2" stroke-dasharray="4 6"/>`
      return content
    }})
  }

  // Preserve reading order, writing space, captions and whole crops. Only
  // reduce image size if that saves a page, and only on the pages that need it.
  function paginate(floor) {
    const pages = []
    let page
    for (const row of rows) {
      if (!page || page.fixed+gap+row.fixed+(page.image+row.image)*floor>body+.001) {
        page={rows:[],fixed:0,image:0}
        pages.push(page)
      }
      page.fixed+=row.fixed+(page.rows.length?gap:0)
      page.image+=row.image
      page.rows.push(row)
    }
    return pages
  }
  let plan = paginate(1)
  if (auto && plan.length>1) {
    for (const floor of [.95,.9,.85]) {
      const candidate=paginate(floor)
      if(candidate.length<plan.length)plan=candidate
    }
  }
  const title = clean(options.title) || '错题重练'
  const titleSize = Math.min(33,(usable-(options.quizSheet?380:150))/Math.max(1,length(title)))
  const label = options.quizSheet?'错题重练':options.practice?'错题练习':'原题练习'
  const pages = plan.map(page => (number,total) => {
    const factor = Math.min(1,(body-page.fixed)/page.image)
    let y=top,content=''
    for(const row of page.rows){
      const divider = y===top ? '' : `<path d="M0 ${-gap/2}H${usable}" stroke="#c7cdd8" stroke-dasharray="4 5"/>`
      content+=`<g transform="translate(${margin} ${y})">${divider}${row.draw(factor)}</g>`
      y+=row.fixed+row.image*factor+gap
    }
    return `<article class="sheet-page" aria-label="${label}第 ${number} 页">
      <svg class="sheet-paper" xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}">
        ${text(margin,69,titleSize,title,650)}
        ${options.quizSheet?text(width-margin-132,68,16,'姓名　'+(options.name||'____________'),400,muted,'end'):''}
        ${text(width-margin,68,19,'共 '+all.length+' 题',500,muted,'end')}
        <path d="M${margin} 92H${width-margin}" stroke="#525c70" stroke-width="2"/>
        ${content}
        <path d="M${margin} 1310H${width-margin}" stroke="#b6bdca"/>
        ${text(margin,1344,16,'拾题　/　'+label,400,muted)}
        ${options.quizSheet?text(width/2,1344,16,'日期　'+(options.date||'____________'),400,muted,'middle'):''}
        ${text(width-margin,1344,16,'第 '+number+' 页　共 '+total+' 页',400,muted,'end')}
      </svg></article>`
  })
  return sheets(items,options,pages)
}
