import { themes } from './templates.js';

const normalize = text => text.normalize('NFKC').toLowerCase().replace(/[\s·,.'’"“”_-]/gu,'');
const synonyms = {
 '이슈 포토':['캔바포토','캔바사진형','이슈사진형'],
 '이슈 브리핑':['캔바브리핑','캔바속보','캔바헤드라인'],
 '포토 뉴스':['포토뉴스','사진뉴스','photonews'],
 '뉴스 브리핑·알파남 추천':['알파남','뉴스브리핑'],
 '미니멀 화이트':['미니멀화이트','깔끔한흰색','심플화이트','흰색미니멀'],
 '크림 에디토리얼':['크림색','크림톤','크림에디토리얼'],
 '매거진 커버':['잡지표지','매거진커버','잡지커버'],
 '포토 카운트다운':['카운트다운'],
 '세리프 인용':['인용구','세리프'],
 '블랙 이야기':['블랙스토리'],
};
export function requestedThemes(text) {
 const q=normalize(text);
 const names=Object.keys(themes);
 const included=[],excluded=new Set();
 for(const name of names){
  for(const term of new Set([normalize(name),...(synonyms[name]||[])])){
   const offset=q.lastIndexOf(term);
   if(offset<0)continue;
   if(/^(은|는|을|를|이|가|으로|로)?(말고|빼고|대신|제외|말아|아니|하지마|바꾸지마)/.test(q.slice(offset+term.length))){
    excluded.add(name);
   }else included.push(name);
  }
 }
 const matches=[...new Set(included)].filter(n=>!excluded.has(n));
 if(matches.length||excluded.size)return matches;
 return names.filter(n=>n.split(/[ ·]/).some(word=>word.length>=2&&q.includes(word)));
}
export function renderPrompt(text,values) {
 return text.replace(/\{(주제|맥락|분야|장수|템플릿|사실|구성|사진|스타일)\}/g,(_,k)=>values[k]??'');
}
export function fingerprint(img){
 const canvas=document.createElement('canvas');
 canvas.width=17;canvas.height=16;
 const c=canvas.getContext('2d');c.drawImage(img,0,0,17,16);
 const pix=c.getImageData(0,0,17,16).data;
 const lum=i=>pix[i]*3+pix[i+1]*6+pix[i+2];
 let bits='';
 for(let y=0;y<16;y++)for(let x=0;x<16;x++){
  const i=4*(17*y+x);bits+=lum(i)>lum(i+4)?'1':'0';
 }
 return bits;
}
export function similar(a,b) {
 if(!a||!b||a.length!==b.length)return false;
 let diff=0;
 for(let i=0;i<a.length;i++)if(a[i]!==b[i]&&++diff>10)return false;
 return true;
}
