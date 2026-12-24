import unittest
import urllib.error
from unittest.mock import patch, MagicMock
from cardnews.images import load_image

class ImageErrors(unittest.TestCase):
    def test_original_access_errors_do_not_leak_url_or_claim_copyright(self):
        for code, expected in [(401,'인증'),(403,'외부 다운로드'),(404,'만료'),(429,'요청 한도')]:
            with self.subTest(code=code), patch('cardnews.images.public_url'), patch('cardnews.images.urllib.request.build_opener') as builder:
                builder.return_value.open.side_effect=urllib.error.HTTPError('https://example.com/?secret=hidden',code,'reason',{},None)
                with self.assertRaises(ValueError) as err: load_image('https://example.com/photo.jpg')
                self.assertIn(expected,str(err.exception))
                self.assertNotIn('hidden',str(err.exception))
                self.assertIn('판정할 수는 없습니다',str(err.exception))

    def test_network_failure_is_actionable(self):
        with patch('cardnews.images.public_url'), patch('cardnews.images.urllib.request.build_opener') as builder:
            builder.return_value.open.side_effect=urllib.error.URLError('secret connection details')
            with self.assertRaisesRegex(ValueError,'연결하지 못했습니다'): load_image('https://example.com/photo.jpg')

    def test_original_bytes_preserved(self):
        with patch('cardnews.images.public_url'), patch('cardnews.images.urllib.request.build_opener') as builder:
            response=builder.return_value.open.return_value.__enter__.return_value
            response.headers.get_content_type.return_value='image/jpeg'
            response.read.return_value=b'original'
            self.assertEqual(load_image('https://example.com/photo.jpg')['dataUrl'],'data:image/jpeg;base64,b3JpZ2luYWw=')
