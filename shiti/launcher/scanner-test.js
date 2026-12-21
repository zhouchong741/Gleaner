// Run via SHITI_QA_SCRIPT with an empty check.zsh library. Intercept every
// device endpoint, including scan, so the tests never touch real hardware.
const originalFetch=window.fetch
const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms))
const check=(ok,label)=>{if(!ok)throw Error(label)}
const hit=selector=>{const el=$(selector);check(el&&!el.disabled,'unavailable '+selector);el.click()}
const dot=(expected,step)=>{
 const actual=$('#rail .device i[data-state]')?.dataset.state
 check(actual===expected,step+' dot: expected '+expected+', got '+actual)
}
const usb={name:'EPSON L4260 Series',transport:'usb',id:'a'.repeat(64)}
const network={...usb,transport:'network',id:'b'.repeat(64)}
const other={name:'平板 <i>设备</i> & 测试'.repeat(6),transport:'usb',id:'c'.repeat(64)}
const scans=[]
let devices=[],probes=0,discovery=0,preferred,fail=''
const reply=(value,status=200)=>new Response(JSON.stringify(value),{status,headers:{'Content-Type':'application/json'}})
window.fetch=async (url,options={})=>{
 const op=url.slice(apiRoot.length)
 if(op==='scanners'){
  discovery++
  preferred=JSON.parse(options.body).preferred
  await wait(50)
  if(fail===op)return reply({error:'模拟搜索失败'},503)
  return reply(devices)
 }
 if(op==='checkScanner'){
  probes++
  if(fail===op)return reply({error:'模拟连接失败'},503)
  const item=devices.find(d=>d.id===JSON.parse(options.body).scanner)
  return reply({...item,dpi:240,depth:8})
 }
 if(op==='scan'){
  scans.push(JSON.parse(options.body))
  return reply({job:'test'})
 }
 if(op==='job/test')return reply({status:'error',stage:'connect',message:'模拟扫描结束'})
 if(['library','save','quit'].includes(op))return originalFetch(url,options)
 throw Error('unexpected call')
}
try{
 check(!catalog.length&&!scannerPrefs().scanner,'empty QA library required')
 dot('idle','initial')
 scannerPrefs().scanner=network
 nav()
 dot('idle','saved preference before discovery')
 delete scannerPrefs().scanner
 desktopCommand('scan')
 dot('pending','search')
 hit('[data-do="startScan"]')
 for(let i=0;i<100&&busy;i++)await wait(30)
 check(!busy&&$('#scannerList')?.textContent.includes('未找到')&&!scans.length,'empty discovery')
 check(discovery===1&&!preferred,'shared discovery')
 dot('idle','no devices')
 fail='scanners'
 hit('#refreshScanners')
 await scannerSearch
 dot('error','search failure')
 fail=''
 devices=[network,usb]
 hit('#refreshScanners')
 dot('pending','search retry')
 await scannerSearch
 check(selectedScanner()?.id===usb.id,'legacy USB first')
 dot('available','discovered USB')
 devices=[network,other]
 await refreshScanners(true)
 check(!selectedScanner()&&$('#testScanner').disabled,'no arbitrary target')
 check(!$('#scannerList i'),'device name escaped')
 hit('#scannerList [data-do="chooseScanner:'+network.id+'"]')
 dot('available','selected without check')
 hit('#testScanner')
 dot('pending','checking')
 await scannerTest
 check(probes===1&&!scans.length&&$('.test-result').textContent.includes('240 dpi'),'check without scan')
 dot('connected','successful check')
 startScannerMonitoring() // The existing manual result must also satisfy startup.
 nav()
 dot('connected','redraw after success')
 // Advance the clock across the discovery deadline without waiting 30 seconds.
 // Each fetch returns fresh objects for the same device IDs.
 const realNow=Date.now,searches=discovery
 let now=realNow()
 try{
  Date.now=()=>now
  hit('#refreshScanners')
  await scannerSearch
  check(discovery===searches+1&&preferred===network.id,'manual refresh bypasses cache')
  dot('connected','manual refresh retained checked endpoint')
  now+=29999
  await refreshScanners()
  check(discovery===searches+1,'discovery cache valid just before 30 seconds')
  now+=2
  nav()
  dot('connected','connection outlives discovery cache')
  await refreshScanners()
  check(discovery===searches+2&&selectedScanner()?.id===network.id,'rediscover same endpoint after 30 seconds')
  dot('connected','rediscovery retained checked endpoint')
  check(probes===1&&!scans.length,'rediscovery did not open a session')
 }finally{Date.now=realNow}
 hit('#scannerList [data-do="chooseScanner:'+other.id+'"]')
 dot('available','switch away from checked device')
 hit('#scannerList [data-do="chooseScanner:'+network.id+'"]')
 dot('available','switching back requires a new check')
 fail='checkScanner'
 hit('#testScanner')
 await scannerTest
 dot('error','connection failure')
 nav()
 dot('error','redraw after failure')
 fail=''
 hit('#testScanner')
 dot('pending','check retry')
 await scannerTest
 dot('connected','check recovery')
 window.shitiScannerChanged(usb,true)
 dot('connected','other transport appeared')
 window.shitiScannerChanged(network,false)
 dot('idle','checked device removed')
 window.shitiScannerChanged(network,true)
 dot('pending','automatic check on reconnect')
 const oldCheck=scannerTest
 window.shitiScannerChanged(network,false)
 window.shitiScannerChanged(network,true)
 await oldCheck
 check(scannerTest&&scannerTest!==oldCheck,'deferred check of new connection')
 await scannerTest
 dot('connected','tested after reconnect')
 const previousProbes=probes
 hit('#refreshScanners')
 window.shitiScannerChanged(network,false)
 window.shitiScannerChanged(network,true)
 await scannerSearch
 await scannerTest
 check(probes===previousProbes+1,'one check after reconnect during refresh')
 dot('connected','retested after refresh')
 hit('.modfoot [data-do="close"]')
 $('#paperName').value='保留卷名'
 $('#paperName').dispatchEvent(new Event('input',{bubbles:true}))
 await flush()
 loadLibrary(await request('library'))
 check(scannerPrefs().scanner.id===network.id&&$('#scanDevice').textContent.includes('局域网'),'persistence')
 const before=discovery
 await refreshScanners()
 check(discovery===before,'reuse recent discovery')
 dot('connected','cached discovery')
 devices=[usb]
 await refreshScanners(true)
 check(discovery===before+1&&preferred===network.id,'refresh waits for saved endpoint')
 check(!selectedScanner(),'offline preference')
 dot('idle','saved device offline with another device available')
 devices=[usb,network]
 await refreshScanners(true)
 await scannerTest
 check(probes===previousProbes+2,'rediscovery after absence checks once')
 dot('connected','rediscovery after absence')
 devices=[usb]
 await refreshScanners(true)
 await perform('scan',scanForm)
 check(!scans.length&&$('#scannerList .missing'),'never fall back to another machine')
 hit('#scannerList [data-do="chooseScanner:'+usb.id+'"]')
 hit('.modfoot [data-do="close"]')
 check($('#paperName').value==='保留卷名','title retained')
 await perform('scan',scanForm).catch(showError)
 check(scans.length===1&&scans[0].scanner===usb.id&&scans[0].title==='保留卷名','pinned scan')
 check(!busy&&$('.task-error').textContent.includes('模拟扫描结束'),'errors visible')
 dot('error','connection failed during scan')
 hit('.task-error .modfoot [data-do="close"]')
 devices=[other]
 delete scannerPrefs().scanner
 await refreshScanners(true)
 check(selectedScanner()?.id===other.id&&$('#scanDevice h4').textContent===other.name,'single generic device')
 check(!$('#scanDevice i')&&!$('#rail .device b i'),'escaped scan page')
 check($('#rail .device').scrollWidth<=$('#rail .device').clientWidth+1,'sidebar overflow')
 check($('#scanDevice').scrollWidth<=$('#scanDevice').clientWidth+1,'form overflow')
 return 'OK'
}catch(error){return ('Scanner '+error.message).slice(0,130)}
finally{window.fetch=originalFetch}
