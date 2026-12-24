import {plan,writingGuide} from './guide.mjs';
import {requestedThemes,renderPrompt,similar} from './request.mjs';
import {styleText} from './layout.js';
import {api} from './api.js';
import {museFiles} from './handoff.mjs';
import {zip} from './archive.js';
const $=id=>document.getElementById(id);
const defaultText=`{분야} 실사 카드뉴스 {장수}장. 주제 {주제}, 맥락 {맥락} 우선.
템플릿 {템플릿}. {스타일}
1080×1350. 원본 좌우·인물·핵심 부위를 보존하고 사진과 글을 분리해. 장마다 다른 사진, 제목 1~2줄·설명 2~3줄.
{사진}
확인된 사실
{사실}
장별 구성
{구성}
첫 질문에 다음 장에서 답해. 한 장이면 답까지 담아. 검색 API로 SNS 구조를 비교하고 포털의 1분~6시간 이내 새 사실을 확인해. 검색 실패·수치 미확인은 밝혀.
사진·제목 일치를 검수해. 표시 없이 사용 가능한 사진을 쓰고 출처·URL·CC는 출력에서 빼. 필요한 광고 고지는 유지해.
이미지와 Instagram 제목·요약글·태그, Threads 본문·주제를 완성해. 편집용 JSON도 줘.
{"cards":[{"title":"제목","body":"설명","photoQuery":"장면","kicker":"머리말","highlight":"강조어"}],"title":"제목","caption":"요약","hashtags":["#주제"],"threadLead":"도입","threads":"본문","threadTopic":"주제"}`;
export function connect({getState,category,refresh,toast,syncInputs,copy,makePhoto,query,download}){
 function templatePrompt(text,explicit=false){
  const candidates=requestedThemes(text);
  const box=$('choices');box.replaceChildren();
  if(candidates.length===1){
   const name=candidates[0];
   if($('template').value!==name){
    $('template').value=name;syncInputs();refresh();
   }
   box.textContent=name+' 적용됨';
   return true;
  }
  if(candidates.length>1){
   box.textContent='어떤 스타일을 사용할까요? ';
   for(const n of candidates){
    const b=document.createElement('button');b.textContent=n;
    b.onclick=()=>{$('styleRequest').value=n;templatePrompt(n)};
    box.append(b);
   }
  }else if(explicit)box.textContent='템플릿 이름을 선택하거나 입력하세요. 기존 스타일을 유지합니다.';
  return false;
 }
 function reset(){
  $('customPrompt').value=getState().customPrompt??defaultText;
  $('styleRequest').value=getState().styleRequest||'';
  $('choices').replaceChildren();
 }
 reset();
 $('styleRequest').oninput=e=>{getState().styleRequest=e.target.value;templatePrompt(e.target.value)};
 $('styleRequest').onkeydown=e=>{if(e.key==='Enter')templatePrompt(e.target.value,true)};
 $('applyStyle').onclick=()=>templatePrompt($('styleRequest').value,true);
 $('context').onchange=e=>{if(/바꿔|변경|템플릿|스타일|으로|적용|로 해/.test(e.target.value))templatePrompt(e.target.value)};
 $('customPrompt').oninput=e=>{getState().customPrompt=e.target.value;templatePrompt(e.target.value)};
 $('defaultPrompt').onclick=()=>{getState().customPrompt=defaultText;reset()};
 function preparePrompt(){
  syncInputs();const s=getState(),cat=category(),n=s.cards.filter(c=>c.photo).length;
  const values={'주제':s.topic||'6시간 이내의 새 소식','분야':cat.name,'장수':s.count,'맥락':s.context||'분야별 기본 흐름',
   '템플릿':s.template,'스타일':styleText(s.template),'사실':$('facts').value||'원문으로 확인한 사실만 사용해 줘.',
   '사진':n===s.count?'이번에 첨부한 사진만 순서대로 써 줘.':'구글·네이버에서 같은 현장의 최신 실사를 찾아 줘. 못 찾으면 부족한 장수를 알려 줘.',
   '구성':plan(cat,s.count).map((step,i)=>{
    const c=s.cards[i]||{};
    const custom=[c.title!==c.focus&&c.title!=='주제를 입력하세요'?c.title:'',c.body].filter(Boolean).join(' · ');
    return (i+1)+'장 '+step.role+(custom?' / 입력 문구 '+custom:'')+(s.context||s.topic?' / 사진 '+(c.photoQuery||'입력한 주제와 이 장의 내용에 맞춰 골라 줘.'):' / 예시 '+step.text+' / 사진 '+(c.photoQuery||step.photo));
   }).join('\n')};
  const txt=renderPrompt($('customPrompt').value,values);
  if(!txt.trim())return '';
  return txt+'\n'+writingGuide(cat,Boolean(s.topic||s.context));
 }
 function updatePreview(){if($('finalDetails').open)$('previewPrompt').value=preparePrompt()}
 $('finalDetails').ontoggle=updatePreview;
 document.addEventListener('change',updatePreview);
 document.addEventListener('click',()=>queueMicrotask(updatePreview));
 $('prompt').onclick=()=>{
  const value=preparePrompt();
  if(!value)return toast('프롬프트를 입력하세요.');
  copy(value);
 };
 $('museBundle').onclick=()=>{
  try{
   const prompt=preparePrompt();
   if(!prompt.trim())return toast('프롬프트를 입력하세요.');
   download(zip(museFiles(getState(),prompt)),'muse-photos-and-prompt.zip');
   toast('사진 묶음을 저장했습니다. ZIP을 풀고 번호순으로 사진을 뮤즈에 첨부하세요.');
  }catch(e){toast(e.message)}
 };
 $('autoFill').onclick=async()=>{
  const s=getState(),provider=$('provider').value,q=query(),status=$('searchStatus'),btn=$('autoFill');
  if(!q||!($('query').value.trim()||$('topic').value.trim()))return toast('주제나 행사·인물을 먼저 입력하세요.');
  const original=s.cards;
  const cache=new Map(),seen=new Set();
  let added=0,failed=0,duplicates=0,small=0,lastError='';
  btn.disabled=true;
  try{
   for(const c of original){
    if(c.photo)continue;
    const keywords=[q,c.photoQuery].filter(Boolean).join(' ');
    status.textContent='최신 사진 검색 중 · '+keywords;
    if(!cache.has(keywords)){
     const res=await api('/api/images',{provider,query:keywords});
     cache.set(keywords,res.items);
    }
    for(const item of cache.get(keywords)){
     if(seen.has(item.image))continue;
     seen.add(item.image);
     try{
      const info=await api('/api/image',{id:item.id});
      const photo=await makePhoto(info.dataUrl,item);
      if(getState()!==s||s.cards!==original||query()!==q||c.photo)return;
      if(original.some(x=>x.photo&&(photo.hash===x.photo.hash||similar(photo.signature,x.photo.signature)))){duplicates++;continue}
      if(Math.min(photo.img.width,photo.img.height)<320){small++;continue}
      c.photo={...photo,context:keywords+' · '+item.title,indexed:item.indexed||'',candidate:true};
      c.protect=[];c.masks=[];added++;refresh();break;
     }catch(e){failed++;lastError=e.message;continue}
    }
   }
   status.textContent=added+'장 추가 · 빈 카드 '+original.filter(c=>!c.photo).length+'장. 장면·촬영일을 확인하세요.'+(duplicates?' 중복 '+duplicates+'개 제외.':'')+(small?' 작은 사진 '+small+'개 제외.':'')+(failed?' 가져오기 실패 '+failed+'개: '+lastError:'');
  }catch(e){status.textContent=added+'장 추가 · 빈 카드 '+original.filter(c=>!c.photo).length+'장. '+e.message}finally{btn.disabled=false}
 };
 return reset;
}
