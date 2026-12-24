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
