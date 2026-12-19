// SHITI_QA only. No exams, API key or scanner required.
const check=(ok,why)=>{if(!ok)throw Error(why)}
const wait=ms=>new Promise(done=>setTimeout(done,ms))
const shot=async name=>{await wait(320);desktopSend('snapshot',{name});await wait(280)}
const selector='#rail [data-do="go:settings"]',entry=()=>$(selector)
const visible=el=>!!el?.getClientRects().length
const hit=el=>{
 check(visible(el)&&!el.disabled,'missing or disabled control')
 el.scrollIntoView({block:'nearest'})
 const r=el.getBoundingClientRect()
 check(el.contains(document.elementFromPoint(r.left+r.width/2,r.top+r.height/2)),'control obscured')
 el.click()
}
// At intermediate window widths the sidebar starts minimized.
const resizeRail=async mini=>{
 const narrow=()=>$('#rail').clientWidth<120
 if(narrow()!==mini)hit($('#top [data-do="menu"]'))
 await wait(320)
 check(narrow()===mini&&$('#rail').scrollWidth<=$('#rail').clientWidth+1,'sidebar size or overflow')
}
const verify=(active,mini=false)=>{
 const button=entry()
 check($$(selector).length===1&&visible(button),'missing or duplicate settings')
 check(!$('#top .profile,#top .avatar,[data-do="profile"],#top [data-do="go:settings"]'),'duplicate top entry')
 check(['menu','help','about'].every(id=>visible($('#top [data-do="'+id+'"]')))&&
   visible($('#rail [data-do="device"]')),'missing navigation control')
 check(button.matches('[aria-current="page"]')===active&&button.classList.contains('active')===active,
   'wrong current page')
 const gear=button.querySelector('svg path[d="'+paths.settings+'"]')?.closest('svg')
 check(visible(gear),'missing settings icon')
 if(!mini){
  check(visible(button.querySelector('.avatar'))&&button.innerText.includes('系统设置')&&
    button.innerText.includes(data.name),'incomplete profile')
 }else check([button.title,button.getAttribute('aria-label')].some(s=>s?.includes('系统设置')),
   'collapsed button missing accessible name')
 if(active){
  check(route==='settings'&&$('#student')?.value===data.name&&$('#top h1')?.textContent==='系统设置','settings not open')
  check(!$('#shownName')&&!$('#view').textContent.includes('当前学生'),'duplicate student row')
  check(['days','space','showNumber','answers','keyEdit','keyState'].every(id=>$('#'+id)),
    'missing settings controls')
 }
}
const rename=async name=>{
 const input=$('#student')
 input.focus()
 input.value=name
 input.dispatchEvent(new Event('input',{bubbles:true}))
 check(data.name===name&&entry().querySelector('.profile-name')?.textContent===name&&
   entry().title.includes(name)&&entry().getAttribute('aria-label')?.includes(name),
   'nickname did not refresh')
 input.dispatchEvent(new Event('change',{bubbles:true}))
 input.blur()
 await flush()
 check((await request('library')).data.name===name,'nickname not persisted')
}
const original=data.name
try{
 go('home')
 await resizeRail(false)
 verify(false)
 hit(entry())
 verify(true)
 await rename('这是十二个字的昵称测试呀')
 verify(true)
 check(entry().scrollWidth<=entry().clientWidth+1,'long nickname overflows settings')
 await rename('小满同学')
 await shot('profile-wide')
 hit($('#rail nav [data-do="go:home"]'))
 await resizeRail(true)
 verify(false,true)
 hit(entry())
 verify(true,true)
 await shot('profile-mini')
 await resizeRail(false)
 verify(true)
 for(const selector of ['#top [data-do="help"]','#top [data-do="about"]','#rail [data-do="device"]']){
  hit($(selector))
  check(visible($('.dialog')),'navigation action not available')
  hit($('.dialog [data-do="close"]'))
 }
 await rename(original)
 verify(true)
 return 'OK'
}catch(e){return 'Profile '+String(e.message).slice(0,90)+' '+String(e.line||'')}
finally{
 if(data.name!==original){data.name=original;save();await flush()}
}
