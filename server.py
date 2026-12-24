"""Local HTTP entry point. Run: python server.py"""
import argparse
import json
import mimetypes
import urllib.parse
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from cardnews.config import KEYS, MAX_BODY
from cardnews.providers import search_images, recent_news, CANDIDATES
from cardnews.images import load_image

ROOT = Path(__file__).resolve().parent

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def json(self,data,status=200):
        raw=json.dumps(data,ensure_ascii=False).encode()
        self.send_response(status); self.send_header('Content-Type','application/json; charset=utf-8'); self.send_header('Cache-Control','no-store'); self.end_headers(); self.wfile.write(raw)
    def valid_origin(self):
        port=self.server.server_port
        host=self.headers.get('Host','')
        origin=self.headers.get('Origin')
        return host in (f'127.0.0.1:{port}',f'localhost:{port}') and (not origin or origin in (f'http://127.0.0.1:{port}',f'http://localhost:{port}'))
    def do_GET(self):
        if not self.valid_origin(): return self.json({'error':'로컬 접속만 허용됩니다.'},403)
        path=urllib.parse.urlparse(self.path).path
        if path=='/api/status': return self.json({'naver':bool(KEYS['NAVER_OPENAPI_CLIENT_ID'] and KEYS['NAVER_OPENAPI_CLIENT_SECRET']),'google':bool(KEYS['GOOGLE_CSE_API_KEY'] and KEYS['GOOGLE_CSE_ID']),'daum':bool(KEYS['KAKAO_REST_API_KEY']),'version':'0.3.2'})
        relative='index.html' if path=='/' else urllib.parse.unquote(path.lstrip('/'))
        target=(ROOT/'web'/relative).resolve()
        if not target.is_relative_to((ROOT/'web').resolve()) or not target.is_file(): return self.json({'error':'파일을 찾을 수 없습니다.'},404)
        self.send_response(200); self.send_header('Content-Type','text/javascript' if target.suffix in ('.js','.mjs') else mimetypes.guess_type(target)[0] or 'application/octet-stream'); self.end_headers(); self.wfile.write(target.read_bytes())
    def do_POST(self):
        if not self.valid_origin(): return self.json({'error':'로컬 접속만 허용됩니다.'},403)
        try:
            size=int(self.headers.get('Content-Length','0'))
            if not 0<size<=MAX_BODY: raise ValueError('요청 크기가 올바르지 않습니다.')
            d=json.loads(self.rfile.read(size))
            if self.path=='/api/settings':
                for k in KEYS:
                    if k in d: KEYS[k]=str(d[k]).strip()
                return self.json({'ok':True})
            q=str(d.get('query','')).strip()[:250]
            if self.path in ('/api/images','/api/news') and not q: raise ValueError('검색어를 입력하세요.')
            if self.path=='/api/images': return self.json({'items':search_images(d.get('provider'),q)})
            if self.path=='/api/news': return self.json({'items':recent_news(q)})
            if self.path=='/api/image':
                item=CANDIDATES.get(d.get('id'))
                if d.get('id') and not item: raise ValueError('검색 후보가 만료됐습니다. 사진을 다시 검색하세요.')
                return self.json(load_image(item['image'] if item else str(d.get('url',''))))
            return self.json({'error':'지원하지 않는 요청입니다.'},404)
        except (ValueError,KeyError,json.JSONDecodeError) as e: return self.json({'error':str(e)},400)
        except Exception: return self.json({'error':'연결에 실패했습니다. 공급자 상태나 이미지 주소를 확인하세요.'},502)

if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('--port',type=int,default=8766); a=parser.parse_args()
    server=ThreadingHTTPServer(('127.0.0.1',a.port),Handler)
    print(f'Muse Pickle Studio: http://127.0.0.1:{a.port}',flush=True)
    server.serve_forever()
