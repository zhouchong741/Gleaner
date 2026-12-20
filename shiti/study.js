// Editor keys are page-local and may be recycled. A study record follows the
// actual box across moves, re-numbering, undo and a partial commit.
function newStudyId(){
 return Array.from(crypto.getRandomValues(new Uint8Array(16)),v=>v.toString(16).padStart(2,'0')).join('')
}
const code=b=>b.pid+'/@study/'+b.studyId

function identifySelections(list,prior=[]){
 const known=new Map(prior.map(b=>[b.key,b]))
 const used=new Set()
 for(const b of list){
  const old=known.get(b.key)
  const id=b.studyId||(old&&old.id===b.id&&old.studyId)
  b.studyId=id&&!used.has(id)?id:newStudyId()
  used.add(b.studyId)
 }
}

// Reproduce 1.14.6's exact lookup once, before the first edit. Retain every
// legacy entry (also orphaned or ambiguous records). Never guess by proximity.
// This only mutates the in-memory snapshot until the next normal rev-checked save.
function upgradeSelections(pid,st,notes,prior){
 const first=new Map(),duplicates=new Set()
 for(const b of st.boxes){
  if(b.id&&first.has(b.id))duplicates.add(b.id)
  if(b.id&&(!first.has(b.id)||b.key<first.get(b.id)))first.set(b.id,b.key)
 }
 const legacy=st.boxes.filter(b=>!b.studyId)
 // Attaching a PDF can reload an unmodified legacy page before its first
 // save. Reuse the in-memory identities, including draft-only detections.
 identifySelections(st.boxes,prior?.boxes)
 for(const b of legacy){
  const suffix=b.id&&first.get(b.id)===b.key?b.id:'custom-'+[b.key,b.x,b.y,b.w,b.h].join('/')
  const old=pid+'/'+suffix
  if(Object.hasOwn(notes,old)){
   const entry={...notes[old]}
   if(suffix===b.id&&duplicates.has(b.id))entry.reviewLegacy=true
   notes[code({...b,pid})]=entry
  }
 }
 if(st.draft)identifySelections(st.draft,[...(prior?.draft||[]),...st.boxes])
}

// Derived indexes never enter archive.json. Catalog objects live for one
// library revision, accepted boxes for one commit, review counts for one day.
let indexedCatalog
function pageIndex(){
 if(indexedCatalog?.source===catalog)return indexedCatalog
 const pages=new Map(),byGroup=new Map(),questions=new Map()
 for(const p of catalog){
  pages.set(p.id,p)
  if(!byGroup.has(p.group))byGroup.set(p.group,[])
  byGroup.get(p.group).push(p)
  if(p.questions)questions.set(p.id,new Map(p.questions.map(q=>[q.id,q])))
 }
 const exams=Array.from(byGroup.values(),list=>list.sort((a,b)=>a.part-b.part))
 const ready=exams.flat().filter(p=>p.questions)
 indexedCatalog={source:catalog,pages,byGroup,questions,exams,ready}
 return indexedCatalog
}
function invalidateSelections(){
 if(indexedCatalog)indexedCatalog.selections=null
}
function selections(){
 const index=pageIndex()
 if(index.selections)return index.selections
 const boxes=[],byKey=new Map(),byTopic=new Map()
 for(const p of index.ready){
  for(const item of state(p).boxes){
   const b={...item,pid:p.id,localKey:item.key,key:p.id+'.'+item.key}
   boxes.push(b)
   byKey.set(b.key,b)
   const topic=index.questions.get(p.id).get(b.id)?.topic??'人工圈选'
   if(!byTopic.has(topic))byTopic.set(topic,[])
   byTopic.get(topic).push(b)
  }
 }
 const topics=Array.from(byTopic,([name,items])=>[name,items.length]).sort((a,b)=>b[1]-a[1])
 index.selections={boxes,byKey,byTopic,topics,searchText:new Map()}
 return index.selections
}
function reviewIndex(){
 const index=selections(),day=today()
 if(index.review?.day===day)return index.review
 const due=[],mastered=[]
 for(const b of index.boxes){
  const entry=record(b)
  if(entry.learned)mastered.push(b)
  else if(!entry.date||entry.date<=day)due.push(b)
 }
 return index.review={day,due,mastered}
}
function updateStudy(b,fields){
 data.notes[code(b)]={...record(b),...fields}
 const index=selections()
 index.review=null
 index.searchText.delete(b.key)
 save()
}
