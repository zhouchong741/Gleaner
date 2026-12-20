// Editor keys are page-local and may be recycled. A study record follows the
// actual box across moves, re-numbering, undo and a partial commit.
function newStudyId(){
 return Array.from(crypto.getRandomValues(new Uint8Array(16)),v=>v.toString(16).padStart(2,'0')).join('')
}
const code=b=>b.pid+'/@study/'+b.studyId

function identifySelections(list,prior=[]){
 const known=new Map(prior.map(b=>[b.key,b.studyId]))
 const used=new Set()
 for(const b of list){
  const id=b.studyId||known.get(b.key)
  b.studyId=id&&!used.has(id)?id:newStudyId()
  used.add(b.studyId)
 }
}

// Reproduce 1.14.6's exact lookup once, before the first edit. Retain every
// legacy entry (also orphaned or ambiguous records). Never guess by proximity.
// This only mutates the in-memory snapshot until the next normal rev-checked save.
function upgradeSelections(pid,st,notes){
 const first=new Map()
 for(const b of st.boxes){
  if(b.id&&(!first.has(b.id)||b.key<first.get(b.id)))first.set(b.id,b.key)
 }
 const legacy=st.boxes.filter(b=>!b.studyId)
 identifySelections(st.boxes)
 for(const b of legacy){
  const suffix=b.id&&first.get(b.id)===b.key?b.id:'custom-'+[b.key,b.x,b.y,b.w,b.h].join('/')
  const old=pid+'/'+suffix
  if(Object.hasOwn(notes,old))notes[code({...b,pid})]={...notes[old]}
 }
 if(st.draft)identifySelections(st.draft,st.boxes)
}
