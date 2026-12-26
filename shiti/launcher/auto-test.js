// SHITI_QA_OUTPUT=auto zsh shiti/launcher/source-check.zsh. Synthetic fixture only.
const check=(ok,why)=>{if(!ok)throw Error(why)}
const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms))
const shot=async name=>{await wait(300);desktopSend('snapshot',{name});await wait(350)}
const originalRequest=request,originalPerform=perform,originalWatch=watchJob
const submissions=[]
let cloud=false
try{
 const start=examGroups()[0]
 check(catalog.length===4&&start.length===4&&start.every(p=>
  p.title==='二年级数学单元练习（合成样例）'&&!p.teacher&&draft(p)?.length===2
 ),'need fresh teacher fixture')
 request=async (op,...args)=>{
  if(['recognize','recognizeGroup','matchPDF'].includes(op)){cloud=true;throw Error('unexpected AI request')}
  return originalRequest(op,...args)
 }
 // Use real local images, but capture recognition at the job boundary.
 const pdf=Uint8Array.from(atob('__A4__'),c=>c.charCodeAt(0))
 const mappings=start.slice(0,3).map(p=>({id:p.id,sha:p.body,number:p.part,half:'full'}))
 const {job}=await request('linkPDF',{id:start[0].id,mappings},pdf)
 await watchJob('linkPDF',job)
 finishProgress()
 loadLibrary(await request('library'))
 perform=async (kind,params)=>{submissions.push({kind,params})}
 const [scan,image,done,missing]=examGroups()[0]
 image.teacher.kind='images'
 for(const p of [scan,image,missing]){
  p.stage='prepared'
  delete p.questions
 }
 catalog=catalog.slice() // Reindex the synthetic stage changes.
 const all=catalog
 catalog=[scan]
 resumePage(scan)
 check($('#startAI').disabled&&!$('#agree').checked&&!$('[data-do^="confirmExam:"]')&&
  $('#startAI').textContent.includes('识别错题并匹配原题'),'single sheet changed')
 $('#agree').click()
 $('#startAI').click()
 check(submissions.length===1&&submissions[0].kind==='recognize'&&submissions.pop().params.id===scan.id,'single sheet job')
 catalog=all
 const savedQuestions=done.questions
 delete done.questions
 catalog=catalog.slice()
 resumePage(missing)
 check($('.scan-layout .primary').textContent.includes('整卷识别并匹配原题 · 4 页'),'originals on earlier pages')
 done.questions=savedQuestions
 catalog=catalog.slice()
 const fromScan=(p,batch)=>{
  resumePage(p)
  const button=$(batch?'.scan-layout .primary[data-do^="confirmExam:"]':'.scan-layout [data-do^="confirmPage:"]')
  check(button&&!button.disabled,'missing scan action')
  button.click()
 }
 const checkConsent=async (batch,p)=>{
  if(batch){
   openExam(p,{view:'扫描原卷'})
   check(!$('.exam-summary,.exam-work .more-trigger,.exam-work .output-scope'),'batch actions while viewing scans')
  }
  fromScan(p,batch)
  const scope=$('.exam-approval')
  if(batch){
   check($('.scan-layout .primary').textContent.includes('继续识别整卷')&&
    scope.textContent.includes('已识别的 1 页将跳过')&&!scope.querySelector('[data-do="proofScan:'+done.id+'"]'),
    'completed page included in review')
  }
  const agree=$(batch?'#batchAgree':'#agree'),submit=$(batch?'#runExam':'#startAI')
  const kind=batch?'recognizeGroup':'recognize'
  check(!agree.checked&&submit.disabled,'missing consent gate '+kind)
  if(p.teacher){
   const text=scope.textContent
   check(['原版','DeepSeek','计费','选框','逐题'].every(word=>text.includes(word)),'disclosure '+kind)
   const pictures=Array.from(scope.querySelectorAll('.proof-image img'))
   check(pictures.length===(batch?5:2),'wrong proof count '+kind)
   await Promise.all(pictures.map(img=>img.decode()))
   await shot(batch?'auto-group':'auto-single')
   scope.querySelector('[data-do="proofOriginal:'+p.id+'"]').click()
   const zoom=$('.proof-zoom img')
   check(zoom?.getAttribute('src')===fileURL(p,'aligned.png'),'wrong original '+kind)
   $('[data-do="proofBack"]').click()
  }
  // Bypassing a disabled button must still hit the handler's consent check.
  if(batch)await handleExam('runExam',p.id)
  else await handleLive('recognize')
  check(!submissions.length,'unapproved '+kind)
  agree.click()
  check(agree.checked&&!submit.disabled,'approval did not enable '+kind)
  submit.click()
  check(submissions.length===1&&submissions[0].kind===kind,'wrong job count or kind '+kind)
  return submissions.pop().params
 }
 const approved=await checkConsent(false,scan)
 check(approved.id===scan.id&&approved.sha===scan.body&&approved.originalVersion===scan.teacher.version&&
       approved.originalSha&&approved.originalSha===scan.teacher.alignedSha,'single approval')
 scan.teacher.version='changed'
 try{await handleLive('recognize')}catch(e){check(e.message.includes('核对'),'stale approval error')}
 check(!submissions.length&&!$('#agree').checked&&$('#startAI').disabled,'approval survived replacement')
 scan.teacher.version=approved.originalVersion
 const bare=await checkConsent(false,missing)
 check(bare.id===missing.id&&bare.sha===missing.body&&!bare.originalVersion,'unexpected original')
 const group=await checkConsent(true,scan)
 check(group.group===scan.group&&group.pages.length===4,'group membership')
 for(const p of [scan,image,done,missing]){
  const page=group.pages.find(q=>q.id===p.id)
  check(page?.sha===p.body&&page.originalVersion===(p===done?undefined:p.teacher?.version),'group approval '+p.part)
  check(page.originalSha===(p===done?undefined:p.teacher?.alignedSha),'group original digest '+p.part)
 }
 closeDialog()

 // A retry is a separate decision, even when the ordinary privacy check passed.
 missing.retryAI='a'.repeat(32)
 for(const batch of [false,true]){
  if(batch){openExam(scan,{batch:true});confirmExam(scan.id)}
  else fromScan(missing,false)
  const go=$(batch?'#runExam':'#startAI')
  $(batch?'#batchAgree':'#agree').click()
  check(go.disabled&&$('#retryAIConsent')&&!$('#retryAIConsent').checked,'unknown result without guard')
  if(batch)await handleExam('runExam',scan.id)
  else await handleLive('recognize')
  check(!submissions.length,'unknown result sent without consent')
  $('#retryAIConsent').click()
  check(!go.disabled,'explicit retry still disabled')
  go.click()
  const {params}=submissions.pop()
  check((batch?params.pages.find(q=>q.id===missing.id):params).retry===missing.retryAI,'retry token')
  closeDialog()
 }
 delete missing.retryAI
 missing.recoverAI=true
 fromScan(missing,false)
 check($('#startAI').textContent.includes('恢复本机结果')&& !$('#retryAIConsent'),'missing local recovery')
 $('#agree').click()
 $('#startAI').click()
 check(submissions.pop().params.recoverAI,'local recovery must not silently send')
 scan.teacher.pendingAlignment=true
 fromScan(scan,true)
 check(!$('#batchAgree')&&!$('#runExam')&&$('.dialog .source-button').textContent.includes('待重新对齐'),'stale group alignment')
 fromScan(scan,false)
 check(!$('#agree')&&!$('#startAI')&&!$('.proof-image')&&$('.dialog .source-button').textContent.includes('待重新对齐'),'stale alignment')
 pdfDialog(scan)
 check($('#sourcePreview').src.includes('pdf.png')&&!$('#sourcePreview').src.includes('aligned.png'),'stale original shown')
 closeDialog()

 // A fresh load must be enough to recover the auto match without a manual report.
 loadLibrary(await request('library'))
 const p=examGroups()[0][0],st=state(p)
 p.teacher.reliable=true
 const [a,b]=draft(p)
 const row=box=>printRow({...box,pid:p.id})
 check(!mixNote(row(b)),'routine crop warning')
 const items=[a,b].map(({key,id,x,y,w,h},i)=>({
  pid:p.id,part:p.part,key,from:{key,id,x,y,w,h},matched:i===1,title:'样例题',instruction:'',
  ...(i===1?{x,y:y+4,w,h:h-8}:{})
 }))
 const report={id:p.id,part:p.part,body:p.body,version:p.teacher.version,model:'offline',usage:{},elapsed:0,items}
 p.autoMatch=report
 const before=JSON.stringify(st)
 check(mixNote(row(a)).includes('核对'),'unmatched item not flagged')
 check(sameRegion(row(b).original,items[1])&&!mixNote(row(b)),'missing exact match')
 await openMixedPreview(p,draft(p).map(box=>({...box,pid:p.id})),{tools:'',actions:''})
 check($$('.mixed-preview .mix-note').length===1,'unexpected warnings')
 for(const mode of ['ai','original']){
  $('.mixed-preview [data-mix-index="1"] [data-mode="'+mode+'"]').click()
  const preview=livePreviews.get($('.mixed-preview'))
  check(preview.rows[1].mode===mode&&row(b).mode==='original','preview-only switch '+mode)
 }
 closeDialog()
 check(JSON.stringify(st)===before,'preview mutated selections')
 st.draft=[b]
 check(sameRegion(row(b).original,items[1]),'lost surviving match')
 b.x+=1
 check(sameRegion(row(b).original,b),'manual crop overwritten')
 b.x-=1
 p.teacher.version='new-original'
 check(sameRegion(row(b).original,b),'stale original')
 p.teacher.version=report.version
 p.autoMatch={body:p.body,version:p.teacher.version,failed:true}
 check(mixNote(row(b)).includes('核对')&&sameRegion(row(b).original,b),'failed comparison fallback')
 check(!cloud&&!dirty,'unexpected write or cloud request')
 // Only a failed page gets a retry. Inspect the proposed and submitted scopes
 // offline, including a successful retry and the existing whole-exam flow.
 const until=async fn=>{
  for(let i=0;i<250;i++){if(fn())return;await wait(50)}
  throw Error('retry UI timeout')
 }
 p.autoMatch=report
 st.draft=[a,b]
 openEditor(p.id)
 await until(()=>editorWindow()?.setComparison)
 check(!$('.retry-match'),'individual miss shown as job failure')
 p.autoMatch={body:p.body,version:p.teacher.version,failed:true}
 openEditor(p.id)
 await until(()=>editorWindow()?.setComparison&&$('.retry-match'))
 await shot('retry')
 $('.retry-match').click()
 await until(()=>$('#runMatch')&&!busy)
 check($('#runMatch').disabled&&$$('.ai-pages img').length===1&&$('.ai-pages img').getAttribute('src')===fileURL(p,'aligned.png'),'retry scope')
 await runSourceMatch(p.id)
 check(!cloud&&$('#runMatch').disabled,'unapproved retry')
 let submitted=null
 request=async (op,params,...args)=>{
  if(op==='matchPDF'){
   submitted=params
   return {job:'offline-retry'}
  }
  if(['recognize','recognizeGroup'].includes(op))throw Error('unrelated recognition')
  return originalRequest(op,params,...args)
 }
 watchJob=async (kind,job)=>{
  check(kind==='matchPDF'&&job==='offline-retry','job')
  return {id:p.id,pages:[report]}
 }
 $('#approveMatch').click()
 await runSourceMatch(p.id)
 check(submitted?.pages.length===1&&submitted.pages[0].id===p.id&&submitted.pages[0].alignedSha===p.teacher.alignedSha,'retry included another page')
 check(!$('.retry-match')&&$('.source-report'),'retry still shown after local success')
 closeDialog()
 await askSourceAI(p.id)
 const pending=examPages(p).filter(q=>q.teacher&&q.id!==p.id)
 check(pending.length===2&&$('#runMatch').disabled,'whole exam approval')
 check($$('.ai-pages img').map(img=>img.getAttribute('src')).join()===pending.map(q=>fileURL(q,'aligned.png')).join(),'saved page included in cloud scope')
 watchJob=async()=>({id:p.id,pages:pending.map(q=>({
  id:q.id,version:q.teacher.version,part:q.part,model:'offline',usage:{},
  items:draft(q).map(b=>({key:b.key,pid:q.id,part:q.part,matched:false,title:'样例题'}))
 }))})
 $('#approveMatch').click()
 await runSourceMatch(p.id)
 check(submitted.pages.map(q=>q.id).join()===pending.map(q=>q.id).join(),'mixed submission sent cached pages')
 check(originalRuns.get(p.group).pages.map(q=>q.id).join()===[p,...pending].map(q=>q.id).join(),'missing reused page')
 check($('.source-report')&&matchButton(examPages(p)).includes('查看匹配结果'),'unlocated item mistaken for job failure')
 closeDialog()
 return 'OK'
}catch(e){return 'Auto check '+String(e.message).slice(0,130)+' '+String(e.line||'')}
finally{request=originalRequest;perform=originalPerform;watchJob=originalWatch}
