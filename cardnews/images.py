import base64
import urllib.request
from .security import public_url, SafeRedirect

def load_image(url):
    public_url(url)
    req=urllib.request.Request(url,headers={'User-Agent':'MusePickleStudio/0.1'})
    with urllib.request.build_opener(SafeRedirect()).open(req,timeout=18) as r:
        kind=r.headers.get_content_type()
        if kind not in ('image/jpeg','image/png','image/webp','image/gif'):
            raise ValueError('JPG·PNG·WebP·GIF 이미지 주소가 아닙니다.')
        data=r.read(12*1024*1024+1)
        if len(data)>12*1024*1024: raise ValueError('이미지는 12MB 이하여야 합니다.')
    return {'dataUrl':'data:'+kind+';base64,'+base64.b64encode(data).decode()}

