import json
import urllib.request
import urllib.error

def external_json(url, headers=None):
    req = urllib.request.Request(url,headers={'User-Agent':'MusePickleStudio/0.1',**(headers or {})})
    try:
        with urllib.request.urlopen(req,timeout=18) as r:
            return json.loads(r.read(4*1024*1024))
    except urllib.error.HTTPError as e:
        raise ValueError(f'검색 공급자가 HTTP {e.code}를 반환했습니다. 키·권한·할당량을 확인하세요.') from None

