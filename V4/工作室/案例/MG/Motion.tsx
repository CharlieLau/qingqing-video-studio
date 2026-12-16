import React from 'react'
import {AbsoluteFill,Composition,Sequence,interpolate,registerRoot,useCurrentFrame} from 'remotion'
const blue='#3445fa',ink='#151737',paper='#f6f6f3',lime='#d4ff59'
const linear=(f:number,a:number,b:number)=>interpolate(f,[a,b],[0,1],{extrapolateLeft:'clamp',extrapolateRight:'clamp'})
const ease=(t:number)=>1-(1-t)**4
const font='"Microsoft YaHei",sans-serif'
function Frames(){
 const f=useCurrentFrame()
 const edge=interpolate(f,[0,24],[0,1200],{extrapolateRight:'clamp'})
 return <div style={{position:'absolute',left:360,top:493,width:1200,height:168}}>
 {Array.from({length:24},(_,i)=><div key={i} style={{position:'absolute',left:i*50,width:44,height:148,background:edge>i*50?blue:'#dcdeeb',borderRadius:9}}/>)}
 <div style={{position:'absolute',left:edge-3,top:-32,width:6,height:212,background:'#fa5637'}}/>
 </div>
}
function Science(){
 const f=useCurrentFrame()
 return <AbsoluteFill style={{background:paper,fontFamily:font,color:ink,alignItems:'center'}}>
 <div style={{fontWeight:700,fontSize:38,color:blue,marginTop:165}}>24 fps　/　看一秒钟</div>
 <div style={{fontSize:112,fontWeight:900,marginTop:28}}>{f<48?'一秒，能排几帧？':'一秒，24 帧。'}</div>
 <Sequence from={24} durationInFrames={72}><Frames/></Sequence>
 <div style={{fontFamily:'Consolas',fontSize:76,position:'absolute',top:717}}>{Math.min(24,Math.max(0,f-24))} / 24</div>
 </AbsoluteFill>
}
function Wave({side}:{side:number}){
 const f=useCurrentFrame()
 return <div style={{position:'absolute',top:side?648:427,left:334,display:'flex',alignItems:'center',height:170}}>
 <div style={{width:145,fontSize:96,fontFamily:'Arial',fontWeight:900}}>{side?'B':'A'}</div>
 {Array.from({length:66},(_,i)=>{
 let beat=(.6+.4*Math.cos(i*.29+side*4))*(.3+.7*Math.abs(Math.sin(i*5+side*5)))
 let t=ease(linear(f,i*.14,i*.14+10))
 return <div key={i} style={{marginRight:6,width:11,borderRadius:7,background:side?ink:blue,height:(16+142*beat)*t}}/>
 })}
 </div>
}
function Duet(){
 const f=useCurrentFrame(),inT=ease(linear(f,0,12)),out=ease(linear(f,49,60))
 return <AbsoluteFill style={{background:paper,color:ink,fontFamily:font,overflow:'hidden'}}>
 <AbsoluteFill style={{background:'radial-gradient(circle at 10% 90%,#c4c6ff,transparent 48%)',transform:'scale('+(1+out*.6)+')'}}>
 <div style={{position:'absolute',top:118,left:330,font:'bold 32px Arial',letterSpacing:7,color:blue}}>QINGQING　 /　 TAKE 01 + 02</div>
 <div style={{position:'absolute',top:170,left:310,fontSize:151,fontWeight:900,letterSpacing:-8,transform:'translateY('+((1-inT)*175)+'px)',opacity:inT}}>一句台词，<span style={{color:blue}}>两种演法</span></div>
 <Sequence from={5}><Wave side={0}/></Sequence><Sequence from={13}><Wave side={1}/></Sequence>
 <div style={{position:'absolute',height:446,width:6,top:395,left:467+1136*linear(f,12,47),background:'#ff583b'}}/>
 <div style={{position:'absolute',bottom:104,right:310,fontSize:27,color:'#5b5d79'}}>表演节奏示意</div></AbsoluteFill>
 <AbsoluteFill style={{background:blue,transform:'translateX('+(100*(1-out))+'%)'}}/>
 </AbsoluteFill>
}
const Root=()=> <><Composition id="Frames" component={Science} durationInFrames={96} fps={24} width={1920} height={1080}/><Composition id="Duet" component={Duet} durationInFrames={60} fps={24} width={1920} height={1080}/></>
registerRoot(Root)
