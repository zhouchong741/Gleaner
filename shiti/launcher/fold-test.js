// Run via SHITI_QA_SCRIPT with an empty check.zsh library. No scan or file requests.
const check=(ok,msg)=>{if(!ok)throw Error(msg)}
const pause=ms=>new Promise(done=>setTimeout(done,ms))
const shot=async name=>{await pause(300);desktopSend('snapshot',{name});await pause(300)}
const pages=(day,count,title,subject='数学')=>Array.from({length:count},(_,i)=>{
 const part=count-i,date='2026-12-'+day,group=String(day).padStart(20,'0')
 return {id:part===1?group:group+part,group,part,subject,title,date,size:'A4',
         body:'sample',stage:'prepared',source:'导入图片',created:date+'T10:00:0'+part}
})
const cards=()=>$$('#papersList .exam-card[data-exam]')
const button=card=>card.querySelector('button.exam-toggle[aria-expanded]')
const verify=(...counts)=>{
 const rows=cards()
 check(rows.length===counts.length,'wrong number of exam cards')
 rows.forEach((row,i)=>{
  const toggle=button(row),film=row.querySelector('.exam-film'),n=counts[i]
  check(toggle?.getAttribute('aria-expanded')===String(n>0),'expanded state '+i)
  check(!!film?.getClientRects().length===(n>0),'film visibility '+i)
  if(n)check(film.querySelectorAll('.film-item').length===n,'page count '+i)
 })
}
const search=q=>{
 const input=$('#paperSearch')
 input.value=q
 input.dispatchEvent(new Event('input',{bubbles:true}))
}
const originalThumb=examThumb,initial=catalog,revision=rev
try{
 check(!catalog.length,'requires empty QA library')
 examThumb=p=>`<svg viewBox="0 0 148 210" height="100%" aria-hidden="true">
  <rect width="148" height="210" fill="white"/>
  <text x="74" y="23" text-anchor="middle" font-size="10" fill="#303852">${esc(p.title)}</text>
  <path d="M12 32H136" stroke="#735ee6"/>
  <path d="M14 51H121M14 68H99M14 101H126M14 119H114M14 153H119M14 169H88" stroke="#b7c0d9" stroke-width="3"/>
  <text x="74" y="198" text-anchor="middle" font-size="9" fill="#6b7492">第 ${p.part} 页</text></svg>`
 catalog=[...pages(19,4,'数学单元练习'),...pages(18,2,'数学单元练习'),...pages(17,1,'语文周练','语文')]
 desktopCommand('papers')
 verify(4,0,0)
 await shot('fold-default')
 button(cards()[1]).click()
 verify(4,2,0)
 button(cards()[0]).click()
 verify(0,2,0)
 search('语文')
 check(cards().length===1,'search filter')
 search('')
 verify(0,2,0)
 const menu=cards()[0].querySelector('.more-trigger')
 menu.click()
 check(menu.getAttribute('aria-expanded')==='true'&&cards()[0].querySelector('.more-list [data-do^="again:"]')?.getClientRects().length,'collapsed actions')
 menu.click()
 verify(0,2,0)
 button(cards()[1]).click()
 button(cards()[2]).click()
 verify(0,0,1)
 button(cards()[2]).click()
 verify(0,0,0)
 await shot('fold-closed')
 button(cards()[1]).click()
 catalog=[...pages(20,1,'英语周练','英语'),...catalog]
 desktopCommand('papers')
 verify(1,0,0,0)
 await shot('fold-new')
 check(rev===revision&&!dirty,'fold changed archive')
 return 'OK'
}catch(e){return 'Fold check '+String(e.message).slice(0,100)+' '+String(e.line||'')}
finally{catalog=initial;examThumb=originalThumb}
