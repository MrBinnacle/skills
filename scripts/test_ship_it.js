// Browser checks for the #ship-it opening. Run: node scripts/test_ship_it.js <site folder> <README.md> [screenshot folder]
// Puts the section at the top of a copy of index.html, or tests the page as it is once the section is there.
const fs=require('fs'),path=require('path'),os=require('os'),http=require('http'),{chromium}=require('playwright')
const [site,readme,shots]=process.argv.slice(2),here=__dirname
const dir=fs.mkdtempSync(path.join(os.tmpdir(),'ship-'));fs.cpSync(site,dir,{recursive:true})
let html=fs.readFileSync(path.join(dir,'index.html'),'utf8')
if(!html.includes('id="ship-it"')){
 for(const f of ['ship-it.css','ship-it.js','ship-broken.png','ship-fixed.webp'])fs.copyFileSync(path.join(here,f),path.join(dir,f))
 html=html.replace(/<h1>([^<]*)<\/h1>/,'<h2>$1</h2>').replace('</head>','<link rel="stylesheet" href="ship-it.css"></head>')
  .replace(/(<main[^>]*>)/,(m)=>m+fs.readFileSync(path.join(here,'ship-it.html'),'utf8')).replace('</body>','<script src="ship-it.js"></script></body>')
 fs.writeFileSync(path.join(dir,'index.html'),html)
}
const want=fs.readFileSync(readme,'utf8').match(/```text\r?\n(Find the passing check[^]*?)\r?\n```/)[1].split(/\s+/).join(' ')
const type={'.html':'text/html','.css':'text/css','.js':'text/javascript','.png':'image/png','.webp':'image/webp','.svg':'image/svg+xml','.woff2':'font/woff2'}
const srv=http.createServer((q,r)=>{const f=path.join(dir,decodeURIComponent(q.url.split('?')[0]));fs.existsSync(f)&&fs.statSync(f).isFile()?(r.setHeader('content-type',type[path.extname(f)]||'text/plain'),r.end(fs.readFileSync(f))):(r.statusCode=404,r.end())})
let bad=0,n=0;const ok=(t,c)=>{n++;if(!c)bad++;console.log((c?'PASS ':'FAIL ')+t)}
srv.listen(0,async()=>{
 const base='http://localhost:'+srv.address().port,U=base+'/index.html',b=await chromium.launch()
 const S='#ship-it',shown=p=>p.$$eval(S+' .step',e=>e.map((x,i)=>x.offsetHeight?i:-1).filter(i=>i>=0).join())
 const active=p=>p.evaluate(()=>document.activeElement.textContent)
 const ctx=await b.newContext({permissions:['clipboard-read','clipboard-write']}),p=await ctx.newPage(),away=[],errs=[]
 p.on('request',r=>{if(!r.url().startsWith(base))away.push(r.url())});p.on('pageerror',e=>errs.push(String(e)))
 await p.goto(U)
 ok('one h1, and it is the question',(await p.$$eval('h1',e=>e.map(x=>x.textContent).join('|')))==='The check passed. Ship it?')
 ok('starts on step 1 only',await shown(p)==='0')
 for(const [name,head] of [['Ship it','You just shipped this.'],['Open it first','Good thing you looked.']]){
  await p.goto(U);await p.getByRole('button',{name,exact:true}).click()
  ok(`"${name}" shows the broken picture under "${head}"`,await shown(p)==='1'&&await active(p)===head&&await p.$eval(S+' .duo img',i=>i.naturalWidth===1100))
 }
 await p.click(S+' [data-to="2"]');ok('step 3 asks the better question',await shown(p)==='2'&&/would the check notice/.test(await active(p)))
 await p.click(S+' [data-to="3"]');ok('step 4 shows the repaired picture',await shown(p)==='3'&&await p.$eval(S+' .step:nth-of-type(4) img',i=>i.naturalWidth===1280))
 ok('the request on the page is the README text',(await p.$eval('#ship-it-request',e=>e.textContent))===want)
 await p.click('#ship-it-copy');await p.waitForFunction(()=>document.getElementById('ship-it-msg').textContent)
 ok('the clipboard holds exactly that request',await p.evaluate(()=>navigator.clipboard.readText())===want&&/^Copied/.test(await p.textContent('#ship-it-msg')))
 // keyboard only
 await p.goto(U);await p.$eval(S+' h1',h=>h.focus())
 const key=async k=>{await p.keyboard.press('Tab');const t=await active(p);await p.keyboard.press(k);return t}
 const seq=[await key('Enter'),await key('Space'),await key('Enter')]
 ok('Tab then Enter or Space walks all four steps',seq.join('|')==='Ship it|Ask a better question|Put the space back'&&await shown(p)==='3')
 await p.evaluate(()=>navigator.clipboard.writeText('x'));const c=await key('Enter');await p.waitForFunction(()=>document.getElementById('ship-it-msg').textContent)
 ok('the next Tab stop is Copy, and Enter copies',c==='Copy the request'&&await p.evaluate(()=>navigator.clipboard.readText())===want)
 const links=[];for(let i=0;i<4;i++){await p.keyboard.press('Tab');links.push(await p.evaluate(()=>document.activeElement.getAttribute('href')))}
 ok('then the fix, checks demo, harness demo and HUD, in that order',links.slice(1).join()==='check-demo.html,skill-harness-demo.html,hud.html')
 await p.goto(U);await p.$eval(S+' h1',h=>h.focus());await p.keyboard.press('Tab')
 ok('a focused button has a visible outline',await p.evaluate(()=>{const s=getComputedStyle(document.activeElement);return s.outlineStyle!=='none'&&parseFloat(s.outlineWidth)>=2}))
 ok('nothing is requested from another site',away.length===0);ok('no script errors',errs.length===0)
 // copy refused, and copy missing
 for(const [t,init] of [['refused',()=>{Object.defineProperty(navigator,'clipboard',{value:{writeText:()=>Promise.reject(Error('no'))}})}],['missing',()=>{Object.defineProperty(navigator,'clipboard',{value:undefined})}]]){
  const q=await (await b.newContext()).newPage();await q.addInitScript(init);await q.goto(U)
  for(const i of [1,2,3])await q.locator(`${S} [data-to="${i}"]`).first().click()
  await q.click('#ship-it-copy');await q.waitForFunction(()=>document.getElementById('ship-it-msg').textContent)
  ok(`clipboard ${t}: the whole request is selected and the page says so`,(await q.evaluate(()=>getSelection().toString().trim()))===want&&/selected/.test(await q.textContent('#ship-it-msg')))
 }
 // no JavaScript
 const nj=await b.newContext({javaScriptEnabled:false,viewport:{width:390,height:844}}),j=await nj.newPage();await j.goto(U)
 ok('JavaScript off: all four steps and the request show, and no dead buttons',await j.locator(S+' .step').evaluateAll(e=>e.every(x=>x.offsetHeight>0))&&await j.locator('#ship-it-request').isVisible()&&await j.locator(S+' button:visible').count()===0)
 if(shots)await j.locator(S).screenshot({path:path.join(shots,'no-script-390.png')})
 // widths, both schemes, and doubled text
 for(const w of [320,360,390,768,880,1024,1280,1440])for(const zoom of [100,200]){
  const q=await (await b.newContext({viewport:{width:w,height:w<700?844:900},colorScheme:w%20?'dark':'light'})).newPage();await q.goto(U)
  await q.evaluate(z=>{document.documentElement.style.fontSize=z+'%'},zoom);const out=[]
  for(let i=0;i<4;i++){
   if(i)await q.locator(`${S} [data-to="${i}"]`).first().click()
   out.push(await q.evaluate(()=>{const r=document.getElementById('ship-it');return [...r.querySelectorAll('*')].filter(e=>e.offsetWidth&&(e.getBoundingClientRect().right>innerWidth+.5||e.scrollWidth>e.clientWidth+1&&getComputedStyle(e).display!=='inline')).map(e=>e.tagName+'.'+e.className).join()}))
   if(shots&&zoom===100&&[320,390,1280].includes(w))await q.screenshot({path:path.join(shots,`${w}-step${i+1}.png`)})
  }
  ok(`${w}px at ${zoom}% text: nothing spills or is cut off${out.join('')&&' '+JSON.stringify(out)}`,!out.join(''))
 }
 const f=await (await b.newContext({viewport:{width:390,height:844}})).newPage();await f.goto(U)
 ok('390x844: both choices are on the first screen',await f.$$eval(S+' .step:first-of-type button',e=>e.length===2&&e.every(x=>x.getBoundingClientRect().bottom<=innerHeight)))
 await b.close();srv.close();fs.rmSync(dir,{recursive:true});console.log(bad?`REJECTED: ${bad} of ${n} failed`:`PASS: ${n} checks`);process.exit(bad?1:0)
})
