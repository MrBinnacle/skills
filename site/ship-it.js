(()=>{
const root=document.getElementById('ship-it'),steps=[...root.querySelectorAll('.step')]
root.classList.add('on')
root.querySelectorAll('button').forEach(b=>{b.hidden=false})
root.querySelectorAll('h1,h2').forEach(h=>{h.tabIndex=-1})
steps.slice(1).forEach(s=>{s.hidden=true})
root.querySelectorAll('[data-to]').forEach(b=>{b.onclick=()=>{
 const next=steps[b.dataset.to],h=next.querySelector('h2')
 steps.forEach(s=>{s.hidden=s!==next})
 if(b.dataset.h)h.textContent=b.dataset.h
 h.focus({preventScroll:true})
 if(root.getBoundingClientRect().top<0)root.scrollIntoView()
}})
const text=document.getElementById('ship-it-request'),msg=document.getElementById('ship-it-msg')
document.getElementById('ship-it-copy').onclick=async()=>{
 try{await navigator.clipboard.writeText(text.textContent);msg.textContent='Copied. Paste it to your coding agent.'}
 catch{getSelection().selectAllChildren(text);msg.textContent='Copying was blocked. The text is selected, so copy it yourself.'}
}
})()
