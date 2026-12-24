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
 return [cat.guide.adapt,
 'Instagram은 짧은 요약 2문단·관련 태그 3~5개, Threads는 대화체 2~5문장·주제 하나.',
 '공유용 GitHub(결과물에 넣지 마) '+cat.guide.share].join('\n');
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
