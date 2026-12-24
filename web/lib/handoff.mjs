const encoder = new TextEncoder();
const extensions = {jpeg:'jpg', png:'png', webp:'webp', gif:'gif'};

// Files already selected in the editor, never another network fetch.
export function museFiles(state, prompt) {
  const cards = state.cards || [];
  if (!cards.length || cards.some(c => !c.photo)) throw Error('빈 카드에 사진을 넣은 뒤 뮤즈 사진 묶음을 받으세요.');
  if (new Set(cards.map(c => c.photo.data)).size !== cards.length) throw Error('중복 사진을 다른 원본으로 교체하세요.');
  if (cards.some(c => c.masks?.length)) throw Error('이 묶음은 원본 사진을 전달합니다. 가림 편집이 필요한 사진은 편집 완료 파일로 교체한 뒤 받으세요.');
  const files = [], records = [], mapping = [];
  cards.forEach((card, i) => {
    const photo = card.photo;
    const match = /^data:image\/(jpeg|png|webp|gif);base64,([A-Za-z0-9+/=]+)$/.exec(photo.data || '');
    if (!match) throw Error(`${i+1}장 사진 파일 형식을 확인하세요.`);
    const bytes = Uint8Array.from(atob(match[2]), c => c.charCodeAt(0));
    const name = `photo-${String(i+1).padStart(2,'0')}.${extensions[match[1]]}`;
    files.push({name, data:bytes});
    mapping.push(`${i+1}장 = ${name}${card.title ? ' / '+card.title : ''}`);
    records.push({card:i+1,file:name,source:photo.source||'',published:photo.published||null,
      collected:photo.collected||null,provider:photo.provider||'user',context:photo.context||'',
      usage:'별도 확인 필요. 검색·다운로드 성공은 재사용 허락을 뜻하지 않습니다.'});
  });
  const instruction = `${prompt.trim()}\n\n첨부 사진 순서\n${mapping.join('\n')}\n위 파일을 실제로 첨부한 뒤 작업해. 사진을 다시 검색하거나 다른 인물로 대체하지 마. 첨부가 누락되면 필요한 번호를 알려 줘. 사진 전체와 인물·핵심 부위를 보존하고 글은 분리해. 마지막 장도 지정 사진과 문구를 맞춰. 이미지·제목·요약글·태그에 출처나 URL을 추가하지 마.`;
  files.push({name:'뮤즈에_붙여넣기.txt',data:encoder.encode(instruction)});
  files.push({name:'사용순서.txt',data:encoder.encode('1. ZIP을 풀어 photo-01부터 사진 파일을 순서대로 휴대폰에 옮깁니다.\n2. Meta AI/뮤즈 대화에 사진 파일을 모두 첨부합니다. ZIP 자체나 내부기록은 첨부하지 않습니다.\n3. 뮤즈에_붙여넣기.txt를 복사해 전송합니다.\n4. 생성된 장수·사진 순서·인물 가림·마지막 장 문구를 확인합니다.\n원본 사진은 재압축·크롭·가림 없이 전달됩니다. 이 기능은 Meta의 직접 검색이나 자동 전송이 아닙니다. 원본의 사용 조건과 앱의 제한은 그대로 적용됩니다.')});
  files.push({name:'내부기록/사진정보.json',data:encoder.encode(JSON.stringify(records,null,2))});
  return files;
}
