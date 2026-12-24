import base64
import urllib.request
import urllib.error
import socket
from .security import public_url, SafeRedirect

def load_image(url):
    public_url(url)
    req=urllib.request.Request(url,headers={'User-Agent':'MusePickleStudio/0.1'})
    try:
        with urllib.request.build_opener(SafeRedirect()).open(req,timeout=18) as r:
            kind=r.headers.get_content_type()
            if kind not in ('image/jpeg','image/png','image/webp','image/gif'):
                raise ValueError('사진 파일이 아닌 페이지 주소입니다. 원문에서 이미지 원본 주소를 확인하거나 사진 파일을 넣으세요.')
            data=r.read(12*1024*1024+1)
            if len(data)>12*1024*1024: raise ValueError('이미지는 12MB 이하여야 합니다.')
    except urllib.error.HTTPError as e:
        messages={401:'원본 사이트의 인증이 필요합니다.',403:'원본 사이트가 외부 다운로드를 허용하지 않습니다.',404:'원본 사진이 없거나 주소가 만료됐습니다.',429:'원본 사이트의 요청 한도에 도달했습니다.'}
        raise ValueError(messages.get(e.code,f'원본 서버 HTTP {e.code} 오류입니다.')+' 원문을 확인하거나 다른 관련 사진을 선택하세요. 이 응답만으로 저작권 상태를 판정할 수는 없습니다.') from None
    except (urllib.error.URLError, TimeoutError, socket.timeout):
        raise ValueError('원본 사진 서버에 연결하지 못했습니다. 잠시 후 재시도하거나 다른 사진을 선택하세요.') from None
    return {'dataUrl':'data:'+kind+';base64,'+base64.b64encode(data).decode()}

