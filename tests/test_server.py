import unittest
from unittest.mock import patch
from datetime import datetime, timezone, timedelta
import email.utils
from cardnews import providers, security
import server

class ServerTests(unittest.TestCase):
    def test_reject_private_image_hosts(self):
        for addr in ['127.0.0.1','10.0.0.1','169.254.169.254','::1']:
            with patch('socket.getaddrinfo', return_value=[(2,1,6,'',(addr,80))]):
                with self.assertRaises(ValueError): security.public_url('http://example.com/photo.jpg')
    def test_image_search_preserves_unknown_capture_date(self):
        data={'items':[{'title':'<b>현장</b>','link':'https://example.com/a.jpg','thumbnail':'https://example.com/t.jpg'}]}
        with patch.dict(server.KEYS,{'NAVER_OPENAPI_CLIENT_ID':'test','NAVER_OPENAPI_CLIENT_SECRET':'test'}),patch.object(providers,'external_json',return_value=data):
            items=server.search_images('naver','행사')
        self.assertEqual(items[0]['title'],'현장');self.assertIsNone(items[0]['published']);self.assertIsNone(items[0]['source'])
    def test_news_freshness_excludes_future_old_and_unknown(self):
        now=datetime.now(timezone.utc)
        items=[{'title':'기사','description':'설명','link':'https://example.com','pubDate':email.utils.format_datetime(now+timedelta(hours=h))} for h in (-7,-1,1)]
        items.append({'title':'시각없음','pubDate':'unknown'})
        with patch.dict(server.KEYS,{'NAVER_OPENAPI_CLIENT_ID':'test','NAVER_OPENAPI_CLIENT_SECRET':'test'}),patch.object(providers,'external_json',return_value={'items':items}):
            result=server.recent_news('행사')
        self.assertEqual(len(result),1);self.assertEqual(result[0]['ageMinutes'],60)
    def test_no_key_has_explicit_state(self):
        with patch.dict(server.KEYS,{'GOOGLE_CSE_API_KEY':'','GOOGLE_CSE_ID':''}):
            with self.assertRaisesRegex(ValueError,'Google Custom Search'):server.search_images('google','사진')

if __name__=='__main__': unittest.main()
