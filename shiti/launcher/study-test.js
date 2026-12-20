// Offline migration of real 1.14.6 key shapes. Run in the QA WebView.
try{
 const check=(ok,msg)=>{if(!ok)throw Error(msg)}
 const pid='a'.repeat(20)
 const a={id:'1-2',key:1,x:1,y:2,w:3,h:4},b={...a,key:2},c={...a,id:null,key:3}
 let st={boxes:[b,a,c],draft:[{...b,x:42},a].map(q=>({...q}))}
 const original={[pid+'/1-2']:{note:'A',learned:true},[pid+'/custom-2/1/2/3/4']:{note:'B',count:5},
  [pid+'/custom-3/1/2/3/4']:{note:'C',star:true},[pid+'/unmatched']:{note:'old'}}
 const notes=structuredClone(original)
 const read=b=>notes[code({...b,pid})]
 const reload=structuredClone(st)
 upgradeSelections(pid,st,notes)
 upgradeSelections(pid,reload,structuredClone(original),st)
 check(JSON.stringify(reload)===JSON.stringify(st),'stable before first save')
 const pending={boxes:[],draft:[{id:'1-1',key:1}]},again=structuredClone(pending)
 upgradeSelections(pid,pending,{})
 upgradeSelections(pid,again,{},pending)
 check(JSON.stringify(pending)===JSON.stringify(again),'unsaved detection on PDF attach')
 check(read(st.boxes[1]).reviewLegacy&&!read(st.boxes[0]).reviewLegacy,'ambiguous legacy number')
 check(read(st.boxes[1]).learned&&read(st.draft[0]).count===5,'draft and accepted')
 st.boxes.splice(1,1)
 st.boxes[0].x=100
 st.boxes[1].y=70
 st.boxes.reverse()
 st=JSON.parse(JSON.stringify(st))
 upgradeSelections(pid,st,notes)
 check(read(st.boxes[1]).note==='B'&&read(st.boxes[0]).star,'stable after removal, move and reload')
 read(st.boxes[1]).note='edited'
 check(Object.keys(original).every(k=>JSON.stringify(notes[k])===JSON.stringify(original[k])),'legacy mutated')
 const fresh=[{key:1,id:'1-2'}]
 identifySelections(fresh)
 check(!read(fresh[0]),'recycled key inherited another record')
 return 'OK'
}catch(e){return e.message}
