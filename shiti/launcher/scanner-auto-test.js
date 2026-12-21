// Empty QA library. Hold discovery and checks open to exercise real navigation
// and the scan handoff without opening a device or producing a scan.
const check=(ok,why)=>{if(!ok)throw Error(why)}
const original=request
const usb={id:'1'.repeat(64),name:'EPSON L4260 Series',transport:'usb'}
const network={...usb,id:'2'.repeat(64),transport:'network'}
const dot=()=>$('#rail .device i').dataset.state
const gate=()=>{
 let release
 const wait=new Promise(resolve=>{release=resolve})
 return {wait,release}
}
let discovery=gate(),probe=gate(),capture=gate()
let lists=0,tests=0,scans=0,active=0,overlap=false,fail=false
let devices=[network,usb]
const targets=[]
request=async(op,params)=>{
 if(op==='scanners'){
  lists++
  if(active)overlap=true
  const items=structuredClone(devices)
  await discovery.wait
  return items
 }
 if(op==='checkScanner'){
  tests++;targets.push(params.scanner)
  if(++active!==1)overlap=true
  await probe.wait
  active--
  if(fail)throw Error('连接失败')
  return {...usb,dpi:300,depth:8}
 }
 if(op==='scan'){
  if(active||params.scanner!==usb.id)overlap=true
  scans++
  return {job:'mock'}
 }
 if(op==='job/mock'){
  await capture.wait
  return {status:'error',stage:'scan',message:'模拟结束'}
 }
 throw Error('unexpected '+op)
}
try{
 check(!catalog.length&&!scannerPrefs().scanner&&!dirty,'requires isolated empty library')
 scannerPrefs().scanner=usb
 startScannerMonitoring()
 startScannerMonitoring()
 check(lists===1&&!tests&&!busy&&route==='home'&&dot()==='pending','nonblocking startup')
 go('papers');go('home')
 check(route==='home'&&$('#view').childElementCount,'homepage while discovering')
 discovery.release()
 await scannerSearch
 check(tests===1&&active===1&&!busy&&dot()==='pending','single automatic probe')
 window.shitiScannerChanged(usb,true)
 window.shitiScannerChanged(network,true)
 go('scan');go('home')
 check(route==='home'&&lists===1&&tests===1&&!scans,'foreground usable while checking')
 probe.release()
 await scannerTest
 check(dot()==='connected'&&!dirty,'green without saving')
 await refreshScanners(true)
 check(tests===1,'manual discovery retained check')
 // The unplug notification must win over a stale listing.
 discovery=gate()
 const listing=refreshScanners(true)
 window.shitiScannerChanged(usb,false)
 discovery.release()
 await listing
 check(!selectedScanner()&&dot()==='idle'&&tests===1,'offline despite same model on network')
 fail=true
 window.shitiScannerChanged(usb,true)
 window.shitiScannerChanged(usb,true)
 await scannerTest
 check(tests===2&&dot()==='error','failed once')
 await refreshScanners(true)
 check(tests===2&&!scannerTest,'no retry loop')
 fail=false
 window.shitiScannerChanged(usb,false)
 probe=gate()
 window.shitiScannerChanged(usb,true)
 go('scan')
 const run=perform('scan',scanForm).catch(e=>check(e.message==='模拟结束','unexpected scan failure'))
 await new Promise(resolve=>setTimeout(resolve,50))
 check(!scans&&tests===3&&active===1,'scan waits for probe')
 probe.release()
 for(let i=0;i<60&&!scans;i++)await new Promise(resolve=>setTimeout(resolve,20))
 check(scans===1&&active===0,'scan after check')
 window.shitiScannerChanged(usb,false)
 window.shitiScannerChanged(usb,true)
 check(tests===3,'no probe during scan')
 capture.release()
 await run
 await scannerTest
 check(tests===4&&dot()==='connected','deferred probe once')
 check(!overlap&&targets.every(id=>id===usb.id)&&!dirty,'overlap, fallback or write')
 return 'OK'
}catch(e){return 'Scanner auto '+e.message}
finally{request=original}
