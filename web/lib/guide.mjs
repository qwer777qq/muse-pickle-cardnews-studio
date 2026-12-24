// Keep the first answer and the closing decision when the user changes the length.
export function plan(cat,count=5){
 const steps=cat.guide.steps.map((step,i)=>({...step,role:cat.focus[i]}));
 const [cover,answer,proof,detail,end]=steps;
 if(count===1)return [{role:'질문과 답',text:cover.text+' '+answer.text+' 결론까지 한 장에 담아.',photo:cover.photo}];
 if(count===2)return [cover,{...answer,text:answer.text+' '+end.text}];
 if(count===3)return [cover,answer,end];
 if(count===4)return [cover,answer,{...proof,text:proof.text+' '+detail.text+' 중 핵심 하나만 골라.'},end];
 const extra=Array.from({length:count-5},(_,i)=>({
  role:'추가 근거 '+(i+1),text:'앞 장과 겹치지 않는 '+cat.name+' 사례나 확인된 조건을 하나 더 설명해.',
  photo:'새 근거 '+(i+1)+'에 맞는 별도 장면'
 }));
 return [cover,answer,proof,detail,...extra,end];
}
export function writingGuide(cat,custom=false){
 const g=cat.guide;
 if(custom)return [
  '사용자가 입력한 주제·맥락을 우선하고 과거 사례의 소재는 가져오지 마.',
  g.adapt,
  '인스타그램은 짧은 문단과 직접 관련된 태그 3~5개, 스레드는 2~5문장과 별도 주제 하나로 써.',
  '편집용 GitHub 주소는 카드나 게시 문구에 넣지 마. '+g.share
 ].join('\n');
 return [
  '사용자 맥락과 확인된 사실이 우선이야. 예시는 주제에 맞게 바꾸고 항목명이나 예시 태그를 그대로 출력하지 마.',
  '인스타그램 · '+g.instagram+' 짧은 문단 사이를 한 줄 띄워. 관련 태그 3~5개를 '+g.tagKeys+' 순서로 골라.',
  '스레드 · '+g.threads+' 2~5문장으로 쓰고 주제는 '+g.topic+'에 맞는 한 가지로 따로 줘.',
  '편집자 공유용 GitHub 주소는 카드와 게시 문안에서 제외해. '+g.share
 ].join('\n');
}
export function guidePreview(cat,count){
 const g=cat.guide;
 return [
  ...plan(cat,count).map((s,i)=>(i+1)+'장 · '+s.role+'\n'+s.text+'\n사진 · '+s.photo),
  '인스타그램 요약글 예시\n'+g.caption,
  '태그 예시 · 소재에 맞게 변경\n'+g.tags,
  '스레드\n'+g.threads
 ].join('\n\n');
}
