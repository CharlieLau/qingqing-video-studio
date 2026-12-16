import React from 'react'
import {registerRoot, Composition, AbsoluteFill, useCurrentFrame, useVideoConfig, interpolate} from 'remotion'

type Layer = [string,string,number,number,number,number,string,number,number,string]
const LayerView=({row,duration,offset}:{row:Layer,duration:number,offset:number})=>{
  const f=useCurrentFrame()-offset
  const {width,height}=useVideoConfig()
  const [type,text,x,y,w,h,color,delay,durationPct,motion]=row
  const t=interpolate(f,[delay*duration/100,(delay+durationPct)*duration/100],[0,1],{extrapolateLeft:'clamp',extrapolateRight:'clamp'})
  const k=1-(1-t)**4
  const leaving=motion.startsWith('merge')
  const px=w*width/100,py=h*height/100
  const moveX=leaving?(motion==='mergeLeft'?-1:1)*px*k:
    (motion==='left'?1:motion==='right'?-1:0)*width*.11*(1-k)
  const moveY=(motion==='rise'?1:motion==='drop'?-1:0)*height*.10*(1-k)
  const zoom=motion==='pop'?k+Math.sin(t*Math.PI)*.115:motion==='spin'?k:1
  const sx=motion==='grow'||motion==='draw'?k:1
  const rot=motion==='spin'?180*(k-1):0
  const opacity=leaving?1-t:Math.min(1,t*3.5)
  const style:React.CSSProperties={position:'absolute',left:(x-w/2)+'%',top:(y-h/2)+'%',width:px,height:py,opacity,
    transformOrigin:sx!==1?'left center':'center',transform:'translate('+moveX+'px,'+moveY+'px) rotate('+rot+'deg) scale('+zoom*sx+','+zoom+')'}
  if(type==='text'){
    const count=Array.from(text).reduce((n,s)=>n+(/[ -~]/.test(s)?.68:1),0)
    const size=Math.min(py*.86,px/Math.max(1,count)*.98)
    return <div style={{...style,color,fontSize:size,fontFamily:'"Microsoft YaHei",Arial,sans-serif',fontWeight:800,whiteSpace:'nowrap',lineHeight:1,display:'flex',justifyContent:'center',alignItems:'center'}}>{text}</div>
  }
  if(type==='arrow')return <div style={{...style,background:color,clipPath:'polygon(0% 39%,72% 39%,72% 4%,100% 50%,72% 96%,72% 61%,0% 61%)'}}/>
  return <div style={{...style,boxSizing:'border-box',background:type==='ring'?'transparent':color,border:type==='ring'?Math.max(2,Math.min(px,py)*.08)+'px solid '+color:undefined,borderRadius:['oval','ring'].includes(type)?'50%':Math.min(34,px*.23,py*.23)}}/>
}
const Film=({scenes}:{scenes:any[]})=>{
  const frame=useCurrentFrame()
  let offset=0
  for(const [i,s] of scenes.entries()){
    if(frame<offset+s.frames)return <AbsoluteFill key={i} style={{background:s.bg,overflow:'hidden'}}>
      {s.layers.map((row:Layer,j:number)=><LayerView key={j} row={row} duration={s.frames} offset={offset}/>)}
    </AbsoluteFill>
    offset+=s.frames
  }
  return null
}
const App=()=> <Composition id="AutoMG" component={Film} width={1920} height={1080} durationInFrames={48} fps={24}
 defaultProps={{scenes:[],vertical:false}}
 calculateMetadata={({props})=>({durationInFrames:props.scenes.reduce((n:number,s:any)=>n+s.frames,0),width:props.vertical?1080:1920,height:props.vertical?1920:1080})}/>
registerRoot(App)

