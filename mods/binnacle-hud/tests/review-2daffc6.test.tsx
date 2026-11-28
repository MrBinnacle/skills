// Reviewer cases from the exact-head review of 2daffc6 (two FAIL findings and five guards).
import { expect, mock, test } from 'claude-code/testing'
const pane = (placement = 'dock') => ({plugin:'binnacle-hud', component:'Pane',requestId:'binnacle-hud',surface:'terminal',viewport:{columns:160,rows:40,isFullscreen:true},props:{title:'Binnacle',isFocused:true,bodyColumns:46,placement,scroll:{offset:0,bodyRows:32},view:{}}}) as const
async function start($:any,on:any, initial:any = {}) {
 mock.clock(on)
 const cells: any = Object.fromEntries(Object.entries(initial).map(([k,value])=>[k,{value,version:1}]))
 const cell=(k:string)=>cells[k]??{value:undefined,version:0}
 on('command.register',()=>({value:undefined})); on('ui.open',()=>({value:{isPlaced:true}})); on('ui.focus',()=>({value:{}}))
 on('session.start',(_:any,e:any)=>({cwd:e.cwd}))
 on('state.get',(_:any,e:any)=>({value:{...cell(e.key)}}))
 on('state.set',(_:any,e:any)=>{const old=cell(e.key); if(e.ifVersion!==undefined&&e.ifVersion!==old.version)return {value:{isSet:false,version:old.version}}; cells[e.key]={value:e.value,version:old.version+1};return {value:{isSet:true,version:old.version+1}}})
 on('prompt.submit',(_:any,e:any)=>({text:e.text}))
 await $.session.start({cwd:'/',surface:'terminal',isInteractive:true})
 const shown=async(placement='dock')=>{const ui=await $.ui.mount(pane(placement));const text=JSON.stringify(await ui.drawn());await ui.unmount();return text}
 return {shown}
}
for(const placement of ['dock','inline']) test(`acceptance: ${placement} refusal says Not sent`,{options:{narrow:'strip'}},async($,on)=>{
 const s=await start($,on,{memory:[{id:'m1',text:'not sent'}],view:{ring:2,expand:1,failed:'injected refusal',refusedLines:['not sent']}})
 const text=await s.shown(placement);expect(text).toContain('Not sent. injected refusal');expect(text.split('Not sent.').length-1).toBe(placement==='dock'?1:2)
})
