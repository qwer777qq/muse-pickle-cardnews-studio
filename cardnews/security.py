import ipaddress
import socket
import urllib.parse
import urllib.request

def public_url(url):
    u = urllib.parse.urlparse(url)
    if u.scheme not in ('http','https') or not u.hostname or u.username or u.password:
        raise ValueError('지원하지 않는 이미지 주소입니다.')
    for result in socket.getaddrinfo(u.hostname, u.port or (443 if u.scheme=='https' else 80), type=socket.SOCK_STREAM):
        if not ipaddress.ip_address(result[4][0]).is_global:
            raise ValueError('외부 공개 이미지 주소만 지원합니다.')
    return url

class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        public_url(newurl)
        return super().redirect_request(req,fp,code,msg,headers,newurl)

