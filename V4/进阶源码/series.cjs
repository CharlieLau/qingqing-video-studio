const base=process.env.STUDIO_URL||'http://127.0.0.1:8740';
const {chromium}=require(require.resolve('playwright-core',{paths:[__dirname+'/web']}));
(async()=>{
const b=await chromium.launch({executablePath:process.env.CHROME_BIN||'C:/Program Files/Google/Chrome/Application/chrome.exe'});
try{
 const p=await b.newPage();await p.goto(base);
 await p.locator('[data-id="harness"]').click();
 await p.getByText('选定并保存台词').click();
 await p.locator('aside').filter({hasText:'已选'}).waitFor();
 await p.locator('details summary').click();
 const res=p.waitForResponse(r=>r.url().includes('/series?'));
 await p.getByText('按确认稿生成封面和视频').click();
 const id=(await (await res).json()).id;
 const row=p.locator('[data-state="完成"]').filter({hasText:id.slice(0,10)});
 await row.waitFor({timeout:150000});await row.click();
 await p.waitForFunction(id=>{const v=document.querySelector('video');return v?.src.endsWith('/clip/'+id)&&v.duration>0},id);
 console.log(id,await p.locator('video').evaluate(v=>v.duration));
 if(!(await p.request.get(base+'/cover/'+id)).ok())throw Error('cover failed')
}finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1})

