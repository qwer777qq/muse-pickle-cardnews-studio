import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {plan,guidePreview,writingGuide} from '../web/lib/guide.mjs';

const read=p=>readFileSync(new URL('../web/'+p,import.meta.url),'utf8');
const catalog=JSON.parse(read('categories.json'));
test('32 separately shareable Korean production prompts',()=>{
 assert.equal(catalog.length,32);
 for(const key of ['share','instagram','threads','caption','tags']){
  assert.equal(new Set(catalog.map(c=>c.guide[key])).size,32);
 }
 for(const [i,c] of catalog.entries()){
  const md=read('prompts/'+c.file), brief=md.split('```')[1];
  assert.equal(c.no,i+1);
  assert.ok(c.guide.share.endsWith('/web/prompts/'+c.file));
  for(const s of [c.name,'원하는 맥락','카드 수: 5','포토 뉴스',c.guide.share,c.guide.instagram,c.guide.threads,c.guide.tagKeys]) assert.ok(brief.includes(s),s);
  assert.equal(new Set(c.guide.steps.map(s=>s.photo)).size,5);
  assert.ok(md.includes(c.guide.tags));
  assert.ok(writingGuide(c).includes(c.guide.share));
  assert.ok(writingGuide(c,true).includes(c.guide.adapt));
  assert.ok(!writingGuide(c,true).includes(c.guide.threads));
  assert.ok(brief.includes(c.guide.adapt));
  assert.ok(guidePreview(c,5).includes(c.guide.caption));
  assert.ok(c.samples.some(s=>s.platform==='Threads'&&s.metrics['조회']));
  assert.ok(c.samples.some(s=>s.platform==='Instagram'));
  for(const step of c.guide.steps)assert.ok(brief.includes(step.photo)&&brief.includes(step.text));
 }
});
test('category roles adapt to 1–20 cards without repeated closings',()=>{
 for(const c of catalog)for(let n=1;n<=20;n++){
  const steps=plan(c,n);
  assert.equal(steps.length,n);
  assert.ok(steps[0].text.includes(c.guide.steps[0].text));
  assert.ok(steps[n===1?0:1].text.includes(c.guide.steps[1].text));
  if(n>1)assert.ok(steps.at(-1).text.includes(c.guide.steps.at(-1).text));
  if(n>2)assert.equal(steps.filter(s=>s.role===c.focus[4]).length,1);
 }
});
