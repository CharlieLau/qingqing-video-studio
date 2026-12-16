const base=process.env.STUDIO_URL||'http://127.0.0.1:8740';
const {chromium}=require(require.resolve('playwright-core',{paths:[__dirname+'/web']}));
const assert=require('node:assert');
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROME_BIN||'C:/Program Files/Google/Chrome/Application/chrome.exe'});
 try {
 const p=await browser.newPage({viewport:{width:1360,height:900}});
 await p.goto(base);
 await p.locator('[data-id="demo"]').click();
 await p.getByText('选定并保存台词').click();
 await p.locator('aside').filter({hasText:'已选'}).waitFor();
 const ids=[];
 p.on('response',async r=>{if(r.url().endsWith('/make/demo'))ids.push(await r.json())});
 await p.locator('input[maxlength]').fill('八折提醒 '+Date.now());
 await p.getByText('生成视频').dblclick();
 await p.locator('aside').filter({hasText:/沿用任务|已提交/}).waitFor();
 for(let i=0;i<100 && ids.length<2;i++)await p.waitForTimeout(100);
 assert.equal(ids.length,2);
 const id=ids[0].id;
 assert.ok(id && id===ids[1].id && ids.filter(x=>x.new).length===1);
 await p.reload();
 const row=p.locator('[data-state="完成"]').filter({hasText:id.slice(0,10)});
 await row.waitFor({timeout:120000});
 await row.click();
 await p.waitForFunction(id=>{const v=document.querySelector('video');return v?.src.endsWith('/clip/'+id)&&v.duration>0},id);
 console.log('OK',id,await p.locator('video').evaluate(v=>v.duration));
 await p.locator('[data-id="demo"]').click();
 await p.locator('video').evaluate(v=>{v.currentTime=2.9});
 await p.waitForFunction(()=>{let v=document.querySelector('video');return !v.seeking&&v.readyState>=2});
 if(process.env.SCREENSHOT) await p.screenshot({path:process.env.SCREENSHOT});
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})


