const {chromium}=require(require.resolve('playwright-core',{paths:[__dirname+'/web']}));
const assert=require('node:assert/strict');
(async()=>{
 const b=await chromium.launch({executablePath:process.env.CHROME_BIN||'C:/Program Files/Google/Chrome/Application/chrome.exe'});
 try{
   const p=await b.newPage();
   const visit=async()=>{
     await p.goto(process.argv[2]+'/review');
     await p.getByText('Harness',{exact:true}).click();
     await p.getByText(/最近一次合成/).waitFor();
   };
   await visit();
   if(process.argv[3]==='write'){
     await p.getByText('送审原版').click();
     await p.locator('strong').filter({hasText:'待审'}).waitFor();
     await p.locator('input').fill('改完以后还要再测');
     await p.getByText('退回',{exact:true}).click();
     await p.locator('strong').filter({hasText:'退回'}).waitFor();
     await p.getByText('送审台词修订版').click();
   }
   await p.locator('strong').filter({hasText:'待审'}).waitFor();
   await p.getByText(/改完以后还要再测/).waitFor();
   const log=await p.evaluate(()=>fetch('/review/log').then(r=>r.json()));
   const vote=log.votes.find(r=>r.project==='Harness');
   const now=log.current.find(r=>r.project==='Harness');
   assert.equal(vote.applied,1);assert.notEqual(now.id,vote.batch);
   await p.waitForFunction(()=>document.querySelector('video')?.duration>0);
   console.log('Harness',process.argv[3],now.id,now.state);
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
