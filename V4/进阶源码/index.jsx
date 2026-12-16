import React from 'react';
import {AbsoluteFill, Composition, OffthreadVideo, Img, staticFile,
  useCurrentFrame, interpolate, registerRoot} from 'remotion';

const ink='#18294b';
const fill={width:'100%',height:'100%',objectFit:'cover'};
function Tech({ code, figure, caption }) {
  const frame = useCurrentFrame();
  const detail = interpolate(frame, [35, 44], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  const opacity = interpolate(frame, [0, 12], [0, 1], { extrapolateRight: 'clamp' });
  return (
    <div style={{ height: 410, background: ink, color: '#eaf3ff', borderRadius: 28,
      padding: 32, opacity, display: 'flex', flexDirection: 'column', justifyContent: 'center' }}>
      {figure ? (
        <Img src={staticFile(figure)} style={{ ...fill, objectFit: 'contain' }} />
      ) : (
        <>
          <div style={{ color: '#88ebbf', fontSize: 30 }}>●　●　●</div>
          <pre style={{ fontSize: 43, whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{code}</pre>
          <div style={{ fontSize: 31, color: '#b9d0fc', opacity: detail }}>{caption}</div>
        </>
      )}
    </div>
  );
}

function Product({ screen, focus }) {
  const frame = useCurrentFrame();
  const f = { from: 0, to: 1, scale: 1, rate: 1, origin: '50% 50%', ...focus };
  const zoom = interpolate(frame, [f.from, f.to], [1, f.scale], {
    extrapolateLeft: 'clamp', extrapolateRight: 'clamp',
  });
  return (
    <div style={{ height: 460, overflow: 'hidden', borderRadius: 26 }}>
      <OffthreadVideo muted playbackRate={f.rate} src={staticFile(screen)}
        style={{ ...fill, objectPosition: '50% 30%', transformOrigin: f.origin, transform: `scale(${zoom})` }} />
    </div>
  );
}

function CustomCard({ quote, code, caption }) {
  return (
    <div style={{ height: 410, background: '#ffffff', border: '4px solid #18294b',
      borderRadius: 28, padding: 36, display: 'flex', flexDirection: 'column', justifyContent: 'center' }}>
      <div style={{ fontSize: 44, lineHeight: 1.45, fontWeight: 700, color: ink }}>
        {quote || code || caption || '自定义模板卡片'}
      </div>
    </div>
  );
}

function Episode(props) {
  const {topic,title,line,speaker,template}=props;
  return <AbsoluteFill style={{padding:44,background:'#f1f6ff',color:ink,
    fontFamily:'Microsoft YaHei, sans-serif'}}>
    <div style={{fontSize:34,color:'#365aca',fontWeight:700}}>{topic}</div>
    <div style={{height:194,paddingTop:24,fontSize:53,whiteSpace:'pre-line',lineHeight:1.28,fontWeight:800}}>{title.replace('，','，\n')}</div>
    {template==='product'? <Product {...props}/> : template==='tech'? <Tech {...props}/> : <CustomCard {...props}/>}
    <div style={{display:'flex',gap:26,marginTop:38,alignItems:'center'}}>
      <div style={{flex:1,fontSize:39,lineHeight:1.55,fontWeight:600}}>{line}</div>
      <OffthreadVideo trimBefore={props.trim || 0} src={staticFile(speaker)}
        style={{width:238,height:416,objectFit:'cover',borderRadius:22}}/>
    </div>
  </AbsoluteFill>;
}

function Root(){
  return <Composition id="Episode" component={Episode} width={720} height={1280}
    fps={24} durationInFrames={158}
    calculateMetadata={({props})=>({durationInFrames:props.frames})}/>;
}
registerRoot(Root);
