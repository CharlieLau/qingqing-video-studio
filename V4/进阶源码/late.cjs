const {chromium}=require(require.resolve('playwright-core',{paths:[__dirname+'/web']}));
const assert=require('node:assert/strict');
(async()=>{
 const b=await chromium.launch({executablePath:process.env.CHROME_BIN||'C:/Program Files/Google/Chrome/Application/chrome.exe'});
 try{
 const path=process.argv[2]+'/review';
 const context=await b.newContext();
 const a=await context.newPage(),late=await context.newPage();
 await a.goto(path);
 const send=async label=>{
   const done=a.waitForResponse(r=>r.url().includes('/review/send/'));
   await a.getByText(label,{exact:true}).click();
   const id=(await (await done).json()).id;
   await a.locator('p').filter({hasText:id}).first().waitFor();return id;
 };
 const first=await send('送审 A'); await late.goto(path);
 await late.locator('p').filter({hasText:first}).first().waitFor();
 await a.locator('input').fill('未见拦截，请退回');await a.getByText('退回',{exact:true}).click();
 await a.locator('strong').filter({hasText:'退回'}).waitFor();
 const second=await send('送审 B');
 assert.equal(await a.locator('input').inputValue(),'');
 await late.locator('input').fill('旧批次意见');await late.getByText('通过',{exact:true}).click();
 await late.locator('p').filter({hasText:'仅归档'}).first().waitFor();
 const result=await late.evaluate(()=>fetch('/review/log').then(r=>r.json()));
 assert.equal(result.current[0].id,second);assert.equal(result.current[0].state,'待审');
 assert.equal(result.votes[0].applied,0);assert.equal(result.votes[0].batch,first);
 const final=await send('B 终审');
 const stale=await a.evaluate(async id=>(await fetch('/review/vote/'+id,{method:'POST',headers:{'X-Studio':'1','Content-Type':'application/json'},body:JSON.stringify({decision:'通过',note:'上一步的意见'})})).json(),second);
 assert.equal(stale.applied,false);
 const log=await a.evaluate(()=>fetch('/review/log').then(r=>r.json()));
 assert.equal(log.current[0].id,final);assert.equal(log.current[0].state,'待审');
 console.log('OK: late votes archived; B and final remained pending');
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
