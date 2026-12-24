export function compose(s){
 const join=(...a)=>a.map(v=>String(v||'').trim()).filter(Boolean).join('\n\n');
 const instagram=join(s.title,s.caption,s.tags);
 const threads=join(s.threadLead,s.threads);
 const topic=(s.threadTopic||'').trim().replace(/^#+/,'');
 return {instagram,threads,topic};
}
export function channelFiles(s){
 const {instagram,threads,topic}=compose(s);
 const files=[['Instagram.txt',instagram],['Threads.txt',threads],['Threads-주제.txt',topic]];
 return files.filter(([,text])=>text).map(([name,text])=>({name,data:new TextEncoder().encode(text)}));
}
export function writingBrief(cat){
 const brief=['Instagram','Threads'].map(platform=>{
  const sample=cat.samples.find(s=>s.platform===platform);
  const instruction=platform==='Instagram'?'첫 질문에 답하는 두 문단으로 쓰고 인물·장소 등 실제 내용에 맞는 소수 태그를 따로 줘.':'첫 문장은 짧은 관찰이나 질문으로, 본문은 답을 곁들인 대화체로 써 줘. 주제 하나는 따로 줘.';
  return platform+' — '+instruction+(sample?' 참고할 전개는 '+sample.summary+' (전개만 참고하고 원문 사실과 표현을 가져오지 마).':'');
 });
 return brief.join('\n');
}
