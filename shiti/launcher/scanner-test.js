// Run via SHITI_QA_SCRIPT with an empty check.zsh library. Intercept every
// device endpoint, including scan, so the tests never touch real hardware.
const originalFetch=window.fetch
const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms))
const check=(ok,label)=>{if(!ok)throw Error(label)}
const hit=selector=>{const el=$(selector);check(el&&!el.disabled,'unavailable '+selector);el.click()}
const usb={name:'EPSON L4260 Series',transport:'usb',id:'a'.repeat(64)}
const network={...usb,transport:'network',id:'b'.repeat(64)}
const other={name:'平板 <i>设备</i> & 测试'.repeat(6),transport:'usb',id:'c'.repeat(64)}
const scans=[]
let devices=[],probes=0,discovery=0
const reply=value=>new Response(JSON.stringify(value),{headers:{'Content-Type':'application/json'}})
window.fetch=async (url,options={})=>{
 const op=url.slice(apiRoot.length)
 if(op==='scanners'){discovery++;await wait(50);return reply(devices)}
 if(op==='checkScanner'){
  probes++
  const item=devices.find(d=>d.id===JSON.parse(options.body).scanner)
  return reply({...item,dpi:240,depth:8})
 }
 if(op==='scan'){
  scans.push(JSON.parse(options.body))
  return reply({job:'test'})
 }
 if(op==='job/test')return reply({status:'error',message:'模拟扫描结束'})
 if(['library','save','quit'].includes(op))return originalFetch(url,options)
 throw Error('unexpected call')
}
try{
 check(!catalog.length&&!data.scanner,'empty QA library required')
 desktopCommand('scan')
 hit('[data-do="startScan"]')
 for(let i=0;i<100&&busy;i++)await wait(30)
 check(!busy&&$('#scannerList')?.textContent.includes('未找到')&&!scans.length,'empty discovery')
 check(discovery===1,'shared discovery')
 devices=[network,usb]
 hit('#refreshScanners')
 await scannerSearch
 check(selectedScanner()?.id===usb.id,'legacy USB first')
 devices=[network,other]
 await refreshScanners(true)
 check(!selectedScanner()&&$('#testScanner').disabled,'no arbitrary target')
 check(!$('#scannerList i'),'device name escaped')
 hit('#scannerList [data-do="chooseScanner:'+network.id+'"]')
 hit('#testScanner')
 await scannerTest
 check(probes===1&&!scans.length&&$('.test-result').textContent.includes('240 dpi'),'check without scan')
 hit('.modfoot [data-do="close"]')
 $('#paperName').value='保留卷名'
 $('#paperName').dispatchEvent(new Event('input',{bubbles:true}))
 await flush()
 loadLibrary(await request('library'))
 check(data.scanner.id===network.id&&$('#scanDevice').textContent.includes('局域网'),'persistence')
 devices=[usb]
 await refreshScanners(true)
 check(!selectedScanner(),'offline preference')
 await perform('scan',scanForm)
 check(!scans.length&&$('#scannerList .missing'),'never fall back to another machine')
 hit('#scannerList [data-do="chooseScanner:'+usb.id+'"]')
 hit('.modfoot [data-do="close"]')
 check($('#paperName').value==='保留卷名','title retained')
 await perform('scan',scanForm).catch(showError)
 check(scans.length===1&&scans[0].scanner===usb.id&&scans[0].title==='保留卷名','pinned scan')
 check(!busy&&$('.task-error').textContent.includes('模拟扫描结束'),'errors visible')
 hit('.task-error .modfoot [data-do="close"]')
 devices=[other]
 delete data.scanner
 await refreshScanners(true)
 check(selectedScanner()?.id===other.id&&$('#scanDevice h4').textContent===other.name,'single generic device')
 check(!$('#scanDevice i')&&!$('#rail .device b i'),'escaped scan page')
 check($('#rail .device').scrollWidth<=$('#rail .device').clientWidth+1,'sidebar overflow')
 check($('#scanDevice').scrollWidth<=$('#scanDevice').clientWidth+1,'form overflow')
 return 'OK'
}catch(error){return ('Scanner '+error.message).slice(0,130)}
finally{window.fetch=originalFetch}
