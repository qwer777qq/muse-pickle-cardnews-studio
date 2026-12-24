import email.utils
import html
import re
import urllib.parse
from datetime import datetime, timezone
from .config import KEYS
from .transport import external_json

CANDIDATES = {}

def clean(s):
    return html.unescape(re.sub("<[^>]*>", "", str(s)))

def search_images(provider, query):
    if provider=='naver':
        if not KEYS['NAVER_OPENAPI_CLIENT_ID'] or not KEYS['NAVER_OPENAPI_CLIENT_SECRET']:
            raise ValueError('네이버 이미지 검색 OpenAPI 연결이 필요합니다. 검색광고 키와 API HUB 키는 이 키와 다릅니다. 아래 네이버 이미지 화면 검색은 키 없이 사용할 수 있습니다.')
        data=external_json('https://openapi.naver.com/v1/search/image?'+urllib.parse.urlencode({'query':query,'display':30,'sort':'date'}),{'X-Naver-Client-Id':KEYS['NAVER_OPENAPI_CLIENT_ID'],'X-Naver-Client-Secret':KEYS['NAVER_OPENAPI_CLIENT_SECRET']})
        items=[{'title':clean(x.get('title','')),'image':x['link'],'thumbnail':x.get('thumbnail',x['link']),'source':None,'searchUrl':'https://search.naver.com/search.naver?where=image&query='+urllib.parse.quote(query),'published':None,'dateNote':'최신순 검색 결과. 촬영·최초공개 시각은 원문 확인 필요.'} for x in data.get('items',[])]
    elif provider=='google':
        if not KEYS['GOOGLE_CSE_API_KEY'] or not KEYS['GOOGLE_CSE_ID']:
            raise ValueError('Google Custom Search API 키와 검색엔진 ID가 필요합니다. 아래 구글 이미지 화면 검색은 키 없이 사용할 수 있습니다.')
        data=external_json('https://customsearch.googleapis.com/customsearch/v1?'+urllib.parse.urlencode({'key':KEYS['GOOGLE_CSE_API_KEY'],'cx':KEYS['GOOGLE_CSE_ID'],'q':query,'searchType':'image','num':10,'dateRestrict':'d1','safe':'active'}))
        items=[{'title':clean(x.get('title','')),'image':x['link'],'thumbnail':x.get('image',{}).get('thumbnailLink',x['link']),'source':x.get('image',{}).get('contextLink'),'published':None,'dateNote':'최근 하루 검색 후보. 촬영·최초공개 시각과 이슈 관련성은 원문 확인 필요.'} for x in data.get('items',[])]
    elif provider=='daum':
        if not KEYS['KAKAO_REST_API_KEY']:
            raise ValueError('다음 이미지는 Kakao REST API 키를 연결하세요.')
        data=external_json('https://dapi.kakao.com/v2/search/image?'+urllib.parse.urlencode(
            {'query':query,'size':40,'sort':'recency'}),{'Authorization':'KakaoAK '+KEYS['KAKAO_REST_API_KEY']})
        items=[]
        for x in data.get('documents',[]):
            try:
                indexed=datetime.fromisoformat(x['datetime'])
                age=(datetime.now(timezone.utc)-indexed).total_seconds()
            except (KeyError,ValueError,TypeError): continue
            if not 0<=age<=21600: continue
            items.append(dict(title=x.get('display_sitename','')+' · '+x['datetime'],image=x['image_url'],
                              thumbnail=x.get('thumbnail_url') or x['image_url'],source=x.get('doc_url'),
                              published=None,indexed=x['datetime'],dateNote='검색 문서 시각 기준 6시간 이내'))
    else: raise ValueError('검색 공급자를 선택하세요.')
    now=datetime.now(timezone.utc).isoformat()
    for x in items:
        import uuid
        x.update(id=uuid.uuid4().hex,provider=provider,collected=now)
        CANDIDATES[x['id']]=x
    return items

def recent_news(query):
    if not KEYS['NAVER_OPENAPI_CLIENT_ID'] or not KEYS['NAVER_OPENAPI_CLIENT_SECRET']:
        raise ValueError('6시간 뉴스 검색에는 네이버 검색 OpenAPI 연결이 필요합니다. 키 없이 사용할 때에는 포털에서 확인한 사실을 직접 입력하세요.')
    data=external_json('https://openapi.naver.com/v1/search/news.json?'+urllib.parse.urlencode({'query':query,'display':30,'sort':'date'}),{'X-Naver-Client-Id':KEYS['NAVER_OPENAPI_CLIENT_ID'],'X-Naver-Client-Secret':KEYS['NAVER_OPENAPI_CLIENT_SECRET']})
    now=datetime.now(timezone.utc); items=[]
    for x in data.get('items',[]):
        try: dt=email.utils.parsedate_to_datetime(x['pubDate']).astimezone(timezone.utc)
        except (ValueError,KeyError,TypeError): continue
        age=(now-dt).total_seconds()/60
        if 0<=age<=360:
            items.append({'title':clean(x['title']),'description':clean(x['description']),'url':x.get('originallink') or x['link'],'published':dt.isoformat(),'ageMinutes':round(age),'note':'기사 게시시각 기준 후보. 실제 새 사실·전재·사진 시각은 별도 확인.'})
    return items

