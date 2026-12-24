import {test} from 'node:test';
import assert from 'node:assert/strict';
import {requestedThemes} from '../web/lib/request.mjs';
import {themes} from '../web/lib/templates.js';
import {drawPage} from '../web/lib/layout.js';

test('사용자의 선택과 제외, 모호한 지시를 구분',()=>{
 assert.deepEqual(requestedThemes('포토 뉴스 말고 크림 에디토리얼로 바꿔줘'),['크림 에디토리얼']);
 assert.deepEqual(requestedThemes('잡지 표지처럼'),['매거진 커버']);
 assert.deepEqual(requestedThemes('네이비로'),['네이비 밴드','딥 네이비']);
 for(const name of Object.keys(themes))assert.deepEqual(requestedThemes(name+'로 해줘'),[name]);
});

test('모든 템플릿에서 원본 전체가 보이고 글자는 사진 밖에 위치',()=>{
 for(const template of Object.keys(themes)){
  for(const [naturalWidth,naturalHeight] of [[720,389],[1200,798],[1200,1965],[1080,1080]]){
   const draws=[],words=[];
   const ctx={beginPath(){},rect(){},clip(){},translate(){},transform(){},strokeRect(){},save(){},restore(){},fillRect(){},measureText(t){return {width:45*t.length}},
    createLinearGradient(){return {addColorStop(){}}},drawImage(...a){draws.push(a)},fillText(...a){words.push(a)}};
   const {box}=drawPage(ctx,{template,count:5},{photo:{img:{naturalWidth,naturalHeight}},masks:[],title:'제목',body:'설명',trim:0.2},0);
   const main=draws.at(-1);
   assert.equal(main.length,5);
   assert.ok(box.x>=-1e-6&&box.y>=-1e-6&&box.x+box.w<=1080.00001);
   assert.ok(Math.abs(box.w/box.h-naturalWidth/naturalHeight)<1e-6);
   assert.ok(words.every(([,x,y])=>y>=box.y+box.h));
  }
 }
});
