// Exercise index invalidation, grouping and search on an empty QA library.
const check=(ok,why)=>{if(!ok)throw Error(why)}
const originalSave=save
try{
 check(!catalog.length&&!dirty,'requires an empty QA library')
 save=()=>{}
 const pages={},library=[]
 for(let i=0;i<200;i++){
  const id=(i+1).toString(16).padStart(20,'0')
  const questions=Array.from({length:5},(_,j)=>({id:String(j+1),topic:'分类'+j,keywords:'例题'+i,title:'练习题'}))
  library.push({id,group:Math.floor(i/2),part:2-i%2,questions,title:'合成',subject:'数学'})
  pages[id]={boxes:questions.map((q,j)=>({key:j+1,id:q.id,ok:true})),draft:null}
 }
 loadLibrary({library,data:{pages},rev})
 check(checked().length===1000&&groups().length===5&&paperCount()===100,'wrong totals')
 const b=checked()[0],list=checked()
 check(pageFor(b).part===1&&get(b.key)===b&&findQ(b.id,b.pid).topic==='分类0','index order')
 check(due()===due()&&due().length===1000,'review cache')
 update(b,{learned:true,star:true})
 check(checked()===list&&mastered()[0]===b&&due().length===999,'mastery invalidation')
 filter='已收藏'
 check(bookSelection()[0]===b,'favorite lookup')
 filter='全部';search='新增笔记'
 check(!bookSelection().length,'unexpected note')
 update(b,{note:'新增 笔记',learned:false,date:'9999-01-01'})
 check(bookSelection().length===1&&due().length===999&&!mastered().length,'search invalidation')
 search='';topic='分类0'
 check(bookSelection().length===200,'topic index')
 state(pageFor(b)).boxes.shift()
 invalidateSelections()
 check(!get(b.key)&&bookSelection().length===199&&checked().length===999,'removed selection')
 check(!JSON.stringify(data).includes('byTopic'),'cache entered archive')
 check(!dirty,'unexpected disk mutation')
 return 'OK'
}catch(e){return 'Index '+e.message}
finally{save=originalSave}
