// Independent layouts based on a photo-led carousel and a typographic bulletin.
// Coordinates are in output pixels. No images or fonts from Canva are embedded.
export const photoDesk='이슈 포토';
export const headlineDesk='이슈 브리핑';
export const isDesk=name=>name===photoDesk||name===headlineDesk;
export function roleAt(i,count){
 if(i===0)return '표지';
 if(i===count-1)return '요약';
 return ['핵심','배경','현장'][Math.min(2,i-1)];
}

export function drawDesk(ctx,state,card,index,fit,font,drawPhoto){
 const graphic=state.template===headlineDesk;
 const kind=roleAt(index,state.count);
 const cover=kind==='표지';
 let label=card.kicker?.trim()||({표지:'오늘의 이슈',핵심:'주요 내용',배경:'한 걸음 더',현장:'현장',요약:'마지막 장면'})[kind];
 const num=String(index+1).padStart(2,'0');
 const black='#080809',red='#e51620',yellow=graphic?'#ffdf16':'#ffed24';
 const headline=card.title||card.focus||'제목을 입력하세요';
 const rows=(card.body||'사진에 맞는 설명을 입력하세요.').split('\n').filter(x=>x.trim());
 const list=kind==='요약'&&rows.length>1&&rows.length<=3&&rows.every(x=>/^[-•]\s+/.test(x));
 if(list&&!card.kicker?.trim())label="한눈에 정리";
 if(list)rows.forEach((s,i)=>rows[i]=s.slice(2));
 const width=list?812:934;
 const title=fit(ctx,headline,948,2,cover?108:88,48,900,font);
 const body=fit(ctx,rows.join('\n'),width,list?3:4,graphic?51:46,32,700,font);
 const itemHeight=body.size*1.32+(list?29:0);
 const bodyH=itemHeight*body.lines.length;
 const lineH=title.size*1.1;
 const photoH=Math.min(865,1350-(graphic?221:207)-bodyH-title.lines.length*lineH);
 const overflow=photoH<380||title.over||body.over||(list&&body.lines.length!==rows.length);
 const edge=Math.max(380,photoH);
 ctx.save();ctx.fillStyle=black;ctx.fillRect(0,0,1080,1350);
 const box=drawPhoto(edge);
 ctx.save();ctx.textBaseline='top';ctx.textAlign='left';
 const ribbonY=edge+26;
 ctx.font='900 34px '+font;ctx.letterSpacing='-1px';
 const caption=num+'   ·   '+label;
 const tagWidth=Math.min(815,ctx.measureText(caption).width+48);
 if(cover||graphic||kind==='현장'){
  ctx.fillStyle=red;ctx.fillRect(64,ribbonY,tagWidth,58);
  ctx.fillStyle=graphic?'white':yellow;ctx.fillText(caption,84,ribbonY+9,tagWidth-40);
  if(graphic){
   ctx.save();ctx.translate(64+tagWidth+16,ribbonY);ctx.transform(1,0,-.3,1,15,0);
   for(let i=0;i<3;i++)ctx.fillRect(15*i,0,7,58);
   ctx.restore();ctx.fillStyle=red;ctx.fillRect(tagWidth+155,ribbonY+29,860-tagWidth,3);
  }
 }else{
  ctx.fillStyle=yellow;ctx.fillText(caption,64,ribbonY+9,930);
 }
 const ty=ribbonY+78;
 ctx.font=title.font;ctx.letterSpacing=title.spacing;
 const marked=card.highlight||title.lines.at(-1).split(' ').slice(-2).join(' ');
 title.lines.forEach((line,i)=>{
  const k=line.indexOf(marked);
  const segments=k<0?[[line,false]]:[[line.slice(0,k),false],[marked,true],[line.slice(k+marked.length),false]];
  let x=graphic&&cover?(1080-ctx.measureText(line).width)/2:64;
  for(const [s,accent] of segments){
   ctx.fillStyle=accent?(graphic&&cover?'#ff4046':yellow):(graphic&&cover?yellow:'#fff');
   ctx.fillText(s,x,ty+i*lineH);x+=ctx.measureText(s).width;
  }
 });
 const by=ty+title.lines.length*lineH+42;
 ctx.fillStyle=yellow;
 if(graphic||kind==='배경')ctx.fillRect(64,by-22,graphic?952:142,5);
 ctx.font=body.font;ctx.letterSpacing=body.spacing;
 body.lines.forEach((line,i)=>{
  const y=by+i*itemHeight;
  if(list){
   ctx.fillStyle=graphic?red:yellow;
   if(graphic){
    ctx.strokeStyle=yellow;ctx.lineWidth=2;ctx.strokeRect(64,y,948,itemHeight-10);
    ctx.fillRect(64,y,96,itemHeight-10);ctx.fillStyle='white';
   }
   ctx.fillText((i+1)+'.',graphic?86:64,y+6);
  }
  ctx.fillStyle=graphic&&kind==='현장'&&i===0?yellow:'#f8f8f8';
  ctx.fillText(line,list?185:64,y+(list?6:0));
 });
 ctx.restore();ctx.restore();
 return {box,overflow};
}
