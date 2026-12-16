const fs=require('node:fs'),path=require('node:path')
const {bundle}=require('@remotion/bundler')
const {selectComposition,renderMedia}=require('@remotion/renderer')
const job=JSON.parse(fs.readFileSync(process.argv[2],'utf8'))
async function run(){
 const serveUrl=await bundle({entryPoint:path.resolve(__dirname,'Scene.tsx'),publicDir:null})
 for(const [i,scene] of job.scenes.entries()){
  const opts={serveUrl,browserExecutable:process.argv[3],inputProps:{vertical:job.vertical,scenes:[scene]},timeoutInMilliseconds:90000,chromiumOptions:{gl:'swiftshader'}}
  const composition=await selectComposition({...opts,id:'AutoMG'})
  await renderMedia({...opts,composition,codec:'h264',muted:true,outputLocation:path.join(path.dirname(process.argv[2]),i+'.mp4'),crf:14,concurrency:3,x264Preset:'veryfast'})
 }
}
run().catch(e=>{console.error(e);process.exitCode=1})

