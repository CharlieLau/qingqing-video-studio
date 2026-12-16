const {chromium}=require(require.resolve('playwright-core',{paths:[__dirname+'/web']}));
const assert=require('node:assert/strict');
(async()=>{
 const b=await chromium.launch({executablePath:process.env.CHROME_BIN||'C:/Program Files/Google/Chrome/Application/chrome.exe'});
 try{
   const p=await b.newPage();
   await p.goto(process.env.STUDIO_URL||'http://127.0.0.1:8740');
   const row=p.locator('[data-id="harness"]');
   await row.click();
   const original=await p.locator('textarea').inputValue();
   assert.ok(original.includes('测试'));
   await p.locator('textarea').fill('未保存的修改');
   await p.reload();await row.click();
   assert.equal(await p.locator('textarea').inputValue(),original);
   await p.getByText('选定并保存台词').click();
   await p.locator('aside').filter({hasText:'已选'}).waitFor();
   await p.reload();
   await row.filter({hasText:'已选'}).waitFor();
   console.log('OK: saved Harness, discarded unsaved edit');
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
