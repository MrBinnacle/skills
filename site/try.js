(()=>{
const [builder,host,shell,ver,path,cmd,copy,msg]=['builder','host','shell','version','path','cmd','copy','msg'].map(id=>document.getElementById(id))
builder.hidden=false
function update(){
 const p=path.value,v=ver.value,ps=shell.selectedIndex===0
 let err=!/^\d+\.\d+\.\d+$/.test(v)?'Enter a version like '+(host.value==='pi'?'1.9.1':'2.1.332')+'.':!p.trim()||/^[\s-]|[\s]$|[\x00-\x1f\x7f"‘’“”]/.test(p)?'Enter an unquoted path. Start relative paths with ./': ''
 const arg="'"+p.replaceAll("'",ps?"''":"'\\''")+"'"
 cmd.hidden=!!err
 cmd.textContent=err?'':((ps?'python':'python3')+' ./advantage.py delta '+host.value+' --since '+v+' --against '+arg)
 copy.disabled=!!err
 msg.textContent=err
}
const versions={"claude-code":"",pi:""};let last=host.value
host.onchange=()=>{
 versions[last]=ver.value;last=host.value;ver.value=versions[last]
 ver.placeholder=last==="pi"?"1.9.1":"2.1.332"
 update()
}
builder.oninput=update
copy.onclick=async()=>{
 if(copy.disabled)return
 try{await navigator.clipboard.writeText(cmd.textContent);msg.textContent='Copied. Run it in your terminal.'}
 catch{getSelection().selectAllChildren(cmd);msg.textContent='Command selected. Copy it manually.'}
}
update()
})()
