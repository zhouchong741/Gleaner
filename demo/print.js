// 页面按 900 单位宽排版，预览与打印共用相同的 SVG 坐标和分页。
function sheets(boxes, options = {}, exercisePages = null) {
  if (!boxes.length) return '<div class="sheets"><div class="sheet-empty">选中题目后，这里会显示练习卷</div></div>';
  const { title, date, name, space, answers, showNumber } = options;
  const paperH = 900 * 297 / 210, start = 158, end = paperH - 85;
  const line = y => `<path d="M55 ${y}H845" stroke="#b8bbc6" stroke-width="1.3"/>`;
  const text = (x,y,size,value,weight=400,color='#212530',anchor='start',limit=780) => {
    const len = Array.from(String(value)).reduce((n,c) => n + (c.charCodeAt(0)<128 ? 0.61 : 1),0);
    const px = Math.min(size,limit / Math.max(1,len));
    return `<text x="${x}" y="${y}" text-anchor="${anchor}" font-size="${px}" font-weight="${weight}" fill="${color}">${esc(String(value))}</text>`;
  };
  const wrap = (value, chars) => {
    let rest=String(value||'').trim().replace(/\s+/g,' ')
    const rows=[]
    while(rest.length>chars+3){
      const span=rest.slice(0,chars)
      const cut=Math.max(...['。','，','、','！','？',' '].map(c=>span.lastIndexOf(c)+1))
      const end=cut>chars*.42?cut:chars
      rows.push(rest.slice(0,end))
      rest=rest.slice(end).trim()
    }
    if(rest)rows.push(rest)
    return rows
  }
  const gap = Math.max(0,Math.min(120,Number(space)||0));
  // Pre-laid-out exercises and the independent answer appendix share page numbers.
  const pages = exercisePages ? exercisePages.map(render => ({render})) : [];

  function paginate(key) {
    let y = start;
    const next = () => {
      const page = {key,rows:[]};
      pages.push(page);
      y = start;
      return page;
    };
    let page = next();
    boxes.forEach((b,i) => {
      const q = meta(b);
      const hint = q.instruction || '请根据题意作答。';
      const original = showNumber && q.title ? text(843,23,17,'原卷 · '+q.title,400,'#6a6e7c','end',220) : '';
      let content, height;
      if (key) {
        const answer = wrap(q.answer || '请对照原卷核对', 31);
        const detail = wrap(q.explain, 38);
        content = text(104,23,20,q.topic || q.title || '参考答案',600) + original;
        answer.forEach((s,j) => content += text(104,63+j*33,23,s,600));
        detail.forEach((s,j) => content += text(104,66+answer.length*33+j*29,19,s,400,'#505769'));
        height = 95 + answer.length*33 + detail.length*29;
      } else {
        const scale = Math.min(.88, 785/b.w, (end-start-92-gap)/b.h);
        const w = b.w*scale, h = b.h*scale;
        // 原卷第 1–6 题去掉序号后左端还留有约 45 单位的缩进。
        const inset = !showNumber && /^[1-6]$/.test(b.id) ? 45 * scale : 0;
        const x = Math.min(104-inset,845-w);
        content = text(104,23,20,hint,600,'#212530','start',original?510:740) + original;
        content += `<svg class="sheet-figure" x="${x}" y="46" width="${w}" height="${h}">${crop(b,true,!showNumber)}</svg>`;
        height = 88 + h + gap;
      }
      if (page.rows.length && y+height > end) page = next();
      const index = text(72,23,19,i+1,650,'#262c39','middle',29);
      const divider = page.rows.length ? `<path d="M55 -22H845" stroke="#d7dae2" stroke-dasharray="4 5"/>` : '';
      page.rows.push(`<g transform="translate(0 ${y})">${divider}<circle cx="72" cy="16" r="16" fill="none" stroke="#606478" stroke-width="1.4"/>${index}${content}</g>`);
      y += height;
    });
  }
  if (!exercisePages) paginate(false);
  if (answers) paginate(true);
  const rendered = pages.map(({key,rows,render},i) => {
    if (render) return render(i+1,pages.length);
    const label = key ? '参考答案' : '错题重练';
    return `<article class="sheet-page" aria-label="${label}第 ${i+1} 页">
      <svg class="sheet-paper" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 ${paperH}">
        ${text(450,72,35,(title||'数学错题重练')+(key?' · 参考答案':''),650,'#161b26','middle')}
        ${text(56,112,18,'姓名　'+(name||'____________'),400,'#515765','start',240)}
        ${text(450,112,18,'共 '+boxes.length+' 题',400,'#515765','middle')}
        ${text(844,112,18,'日期　'+(date||'____________'),400,'#515765','end',260)}
        ${line(131)}${rows.join('')}${line(paperH-74)}
        ${text(56,paperH-44,16,'拾题　/　'+label,400,'#737989')}
        ${text(844,paperH-44,16,'第 '+(i+1)+' 页　共 '+pages.length+' 页',400,'#737989','end')}
      </svg>
    </article>`;
  }).join('');
  return '<div class="sheets">'+rendered+'</div>';
}
