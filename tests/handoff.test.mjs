import test from 'node:test';
import assert from 'node:assert/strict';
import {museFiles} from '../web/lib/handoff.mjs';

const state=()=>({cards:Array.from({length:5},(_,i)=>({title:`장면 ${i+1}`,masks:[],photo:{data:'data:image/jpeg;base64,'+btoa('original-'+i),source:'https://example.com/private-origin',published:null}}))});
test('five originals remain byte-identical, with ordered last-card mapping and separate provenance',()=>{
 const files=museFiles(state(),'사용자 맥락 · 포토 뉴스 · 5장');
 assert.equal(files.length,8);
 for(let i=0;i<5;i++)assert.equal(new TextDecoder().decode(files[i].data),'original-'+i);
 const prompt=new TextDecoder().decode(files.find(f=>f.name==='뮤즈에_붙여넣기.txt').data);
 assert.match(prompt,/5장 = photo-05.jpg \/ 장면 5/);
 assert.match(prompt,/사용자 맥락/);
 assert.ok(!prompt.includes('https://example.com'));
 const record=JSON.parse(new TextDecoder().decode(files.find(f=>f.name.endsWith('.json')).data));
 assert.equal(record[4].published,null);
 assert.equal(record[0].source,'https://example.com/private-origin');
});
test('incomplete, duplicate and unapplied edits never become a ready-to-send bundle',()=>{
 let s=state();s.cards[4].photo=null;assert.throws(()=>museFiles(s,''),/빈 카드/);
 s=state();s.cards[4].photo=s.cards[0].photo;assert.throws(()=>museFiles(s,''),/중복/);
 s=state();s.cards[4].masks=[{x:0}];assert.throws(()=>museFiles(s,''),/원본 사진/);
 s=state();s.cards[4].photo.data='https://example.com/image.jpg';assert.throws(()=>museFiles(s,''),/파일 형식/);
});
