import React from 'react';
import { AbsoluteFill, Img, Still, staticFile, registerRoot } from 'remotion';

function Page({ title, figure }) {
  return (
    <AbsoluteFill style={{ background: '#edf4ff', padding: 60, fontFamily: 'Microsoft YaHei', color: '#162545' }}>
      <div style={{ fontSize: 38, fontWeight: 700 }}>庆庆　/　Agent 上线笔记</div>
      <div style={{ fontSize: 83, fontWeight: 900, lineHeight: 1.32, marginTop: 96 }}>{title}</div>
      <Img src={staticFile(figure)} style={{ width: 840, position: 'absolute', bottom: 120, left: 60, borderRadius: 30 }} />
    </AbsoluteFill>
  );
}

registerRoot(() => <Still id="Cover" component={Page} width={960} height={1280} />);
