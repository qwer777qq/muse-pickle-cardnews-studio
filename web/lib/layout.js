import {drawDesk,isDesk} from './news.js';
import { themes } from './templates.js';
const font='"Pretendard Variable",Pretendard,"Noto Sans KR","Apple SD Gothic Neo","Malgun Gothic",sans-serif';
const linesFor=(c,text,width)=>{
 const lines=[];
 for(const paragraph of text.split('\n')){
  let line='';
  for(const word of paragraph.trim().split(/\s+/)){
   const next=line?line+' '+word:word;
   if(c.measureText(next).width>width&&line){lines.push(line);line=word}
   else line=next;
  }
  lines.push(line);
 }
 return lines;
};
function fit(c,text,width,maxLines,initial,min,weight,family){
 for(let size=initial;size>=min;size-=2){
  c.font=weight+' '+size+'px '+family;
  c.letterSpacing=(-size*.042)+'px';
  const lines=linesFor(c,text,width);
  const ok=lines.length<=maxLines&&lines.every(l=>c.measureText(l).width<=width);
  if(ok||size-2<min)return {lines,size,font:c.font,spacing:c.letterSpacing,over:!ok};
 }
}
const styles={
 '이슈 포토':'상단 원본 사진과 하단 검정 지면, 빨강 면과 노란 번호, 왼쪽 흰 굵은 제목과 노란 강조어',
 '이슈 브리핑':'빨간 뉴스 머리표, 노란색 큰 제목과 구분선, 검정 지면, 마지막은 줄별 번호 요약',
 '포토 뉴스':'사진 가장자리를 부드럽게 연장하고 차콜 그라데이션, 왼쪽 금색 번호와 짧은 금색 선, 굵은 흰 제목에 노란 강조어',
 '크림 에디토리얼':'따뜻한 크림 지면과 세리프 제목, 테라코타 번호',
 '미니멀 화이트':'넓은 흰 여백, 검정 제목, 가는 파란 선',
 '매거진 커버':'화보형 테두리와 붉은 머리글, 대형 제목',
 '뉴스 브리핑·알파남 추천':'사진 아래 남색 바탕과 금색 작은 인덱스, 사진 위 띠 금지',
 '코랄 인덱스':'산호색 큰 번호와 왼쪽 정렬',
 '블랙 이야기':'검은 여백, 흰 활자와 중앙 정렬',
 '네이비 밴드':'남색 하단 밴드와 하늘색 강조',
 '포레스트 밴드':'진녹색 하단 밴드와 연두색 강조',
 '포토 카운트다운':'역순 번호와 노란색 포스터',
 '세리프 인용':'명조체와 인용 부호, 가운데 정렬',
 '스카이 포스터':'연한 하늘색 포스터와 파란 중앙 제목',
 '클린 포토':'밝은 회색 액자 속 사진과 회청색 번호',
 '소프트 센터':'라벤더 바탕과 보라색 중앙 제목',
 '나이트 스토리':'보라빛 저녁 그라데이션과 중앙 제목',
 '딥 네이비':'짙은 남색 그라데이션과 왼쪽 파란 제목'
};
export function styleText(name){return styles[name]||name}
export function drawPage(ctx,state,card,index){
 const name=state.template;
 const [paper,ink,accent,alignment]=themes[name];
 if(isDesk(name))return drawDesk(ctx,state,card,index,fit,font,
   height=>placePhoto(ctx,card,0,0,height,true,false,paper,ink));
 const news=name==='포토 뉴스',glow=news||['딥 네이비','나이트 스토리'].includes(name);
 const center=alignment==='center',band=name.endsWith('밴드')||name.startsWith('뉴스 브리핑');
 const inset=['매거진 커버','클린 포토','크림 에디토리얼','미니멀 화이트'].includes(name);
 const serif=['세리프 인용','크림 에디토리얼'].includes(name);
 const heading=card.title||card.focus||'제목을 입력하세요';
 const body=card.body||'확인된 사실을 짧게 입력하세요.';
 const title=fit(ctx,heading,946,2,index===0?98:84,52,900,serif?'"Batang",serif':font);
 const sub=fit(ctx,body,946,2,46,34,600,font);
 const block=46+title.lines.length*title.size*1.14+74+sub.lines.length*sub.size*1.4;
 const y0=1350-76-block, im=card.photo?.img;
 ctx.save();ctx.fillStyle=paper;ctx.fillRect(0,0,1080,1350);
 const top=inset?46:0,pad=inset?46:0,H=y0-top-38;
 const box=placePhoto(ctx,card,top,pad,H,glow,news,paper,ink);
 const x=center?540:72;
 ctx.textAlign=center?'center':'left';ctx.textBaseline='top';
 ctx.letterSpacing='3px';ctx.fillStyle=accent;
 const num=String(name==='포토 카운트다운'?state.count-index:index+1).padStart(2,'0');
 ctx.font='900 33px '+font;
 if(band)ctx.fillRect(0,y0-25,1080,5);
 if(name==='매거진 커버')ctx.fillRect(72,y0-12,205,9);
 if(name==='코랄 인덱스'||name==='포토 카운트다운'){
  ctx.font='900 66px '+font;ctx.fillText(num,x,y0-30);
 }else ctx.fillText(name==='세리프 인용'?'“   '+num+'   ”':num,x,y0-5);
 if(news){ctx.shadowColor='#0009';ctx.shadowBlur=14;ctx.shadowOffsetY=5}
 const start=y0+48;
 ctx.font=title.font;ctx.letterSpacing=title.spacing;
 const key=card.highlight||title.lines.at(-1).split(' ').slice(-2).join(' ');
 title.lines.forEach((line,i)=>{
  const y=start+title.size*1.14*i,pos=line.indexOf(key);
  ctx.fillStyle=ink;
  if(pos<0||!key||!glow){ctx.fillText(line,x,y);return}
  ctx.save();ctx.textAlign='left';
  let at=center?x-ctx.measureText(line).width/2:x;
  for(const [str,col] of [[line.slice(0,pos),ink],[key,accent],[line.slice(pos+key.length),ink]]){
   ctx.fillStyle=col;ctx.fillText(str,at,y);at+=ctx.measureText(str).width;
  }
  ctx.restore();
 });
 ctx.shadowBlur=0;ctx.shadowOffsetY=0;
 const rule=start+title.lines.length*title.size*1.14+25;
 ctx.fillStyle=accent;ctx.fillRect(center?492:72,rule,name==='미니멀 화이트'?936:96,news?6:4);
 ctx.font=sub.font;ctx.letterSpacing=sub.spacing;ctx.fillStyle=ink;
 sub.lines.forEach((s,i)=>ctx.fillText(s,x,rule+46+i*sub.size*1.4));
 ctx.restore();
 return {box,overflow:title.over||sub.over};
}

function placePhoto(ctx,card,top,pad,H,glow,news,paper,ink){
 const im=card.photo?.img;
 ctx.save();
 ctx.beginPath();ctx.rect(0,top,1080,H);if(!news)ctx.clip();
 let box=null;
 if(im){
  const w=im.naturalWidth,h=im.naturalHeight;
  // Preserve the complete source even when an older project stored a crop.
  const scale=Math.min((1080-pad*2)/w,H/h);
  const W=w*scale,ph=h*scale;
  const y=top+(H-ph)*(glow ? .77 : .5);
  box={x:(1080-W)/2,y,w:W,h:ph};
  if(glow){
   ctx.save();ctx.filter='blur(48px)';
   const s=Math.max(1280/w,(H+400)/h);
   ctx.drawImage(im,(1080-w*s)/2,(H-h*s)/2,w*s,h*s);
   ctx.restore();
   const grad=ctx.createLinearGradient(0,0,0,1350);
   grad.addColorStop(0,'#08081125');grad.addColorStop(.52,'#10101644');
   grad.addColorStop(.81,news?'#121216f8':paper);grad.addColorStop(1,news?'#101014':paper);
   ctx.fillStyle=grad;ctx.fillRect(0,0,1080,1350);
  }
  ctx.drawImage(im,box.x,y,W,ph);
  for(const r of card.masks){
   if(card.protect.some(p=>r.x<p.x+p.w&&r.x+r.w>p.x&&r.y<p.y+p.h&&r.y+r.h>p.y))continue;
   ctx.fillStyle=r.color;ctx.fillRect(box.x+r.x*W,y+r.y*ph,r.w*W,r.h*ph);
  }
 }else{
  ctx.fillStyle=ink;ctx.globalAlpha=.08;ctx.fillRect(pad,top,1080-2*pad,H);ctx.globalAlpha=1;
  ctx.font='600 40px '+font;ctx.fillStyle=ink;ctx.textAlign='center';ctx.fillText('이 장의 사진을 선택하세요',540,H/2);
 }

 ctx.restore();
 return box;
}
