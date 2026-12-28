import copy
import importlib.util
import shutil
import tempfile
import unittest
from pathlib import Path

from video.workflow import lecture, media, pipeline
from video.workflow.__main__ import main


class LectureContract(unittest.TestCase):
    def test_default_is_centered_and_has_no_brand(self):
        d=lecture.validate(lecture.template())
        x,_,w,_=d['layout']['screen']
        self.assertEqual(x+w/2,960)
        self.assertEqual(d['layout']['brand'],'')
        self.assertIsNone(d['presenter'])
        self.assertIn('원고만으로 음성 완료',lecture.prompt(d))

    def test_invalid_layout_and_caption_order(self):
        d=lecture.template();d['layout']['screen']=[1900,0,100,100]
        with self.assertRaisesRegex(ValueError,'outside'):lecture.validate(d)
        d=lecture.template();d['output'].update(width=1080,height=1920)
        with self.assertRaisesRegex(ValueError,'16:9'):lecture.validate(d)
        d=lecture.template();d['sections'][0]['captions']=[{'start':1,'end':2,'text':'a'},{'start':1.5,'end':3,'text':'b'}]
        with self.assertRaisesRegex(ValueError,'non-overlapping'):lecture.validate(d)

    def test_prepare_lists_missing_assets_without_claiming_generation(self):
        with tempfile.TemporaryDirectory() as tmp:
            r=Path(tmp);p=r/'lecture.json'
            main(['lecture-init',str(p)])
            plan=lecture.prepare(p,r/'prepared')
            d=pipeline.read(plan)
            self.assertFalse(d['automatic_generation'])
            self.assertEqual(d['pending_assets'][0]['role'],'screen')
            self.assertFalse(d['published'])


@unittest.skipUnless(shutil.which('ffmpeg') and importlib.util.find_spec('PIL'), 'FFmpeg and Pillow required')
class LectureRender(unittest.TestCase):
    def setUp(self):
        from PIL import Image
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.r=Path(self.temp.name)
        Image.new('RGB',(200,300),'cyan').save(self.r/'presenter.png')
        Image.new('RGB',(200,300),'yellow').save(self.r/'page.png')
        media.run(['ffmpeg','-v','error','-f','lavfi','-i','color=c=red:s=180x320:r=30:d=2',
                   '-f','lavfi','-i','anullsrc=r=48000:cl=stereo','-t','2','-c:v','libx264','-c:a','aac',self.r/'screen.mp4'])
        media.run(['ffmpeg','-v','error','-f','lavfi','-i','anullsrc=r=48000:cl=mono','-t','1',self.r/'voice.wav'])
        self.job=lecture.template();self.job['output'].update(width=640,height=360)
        self.job['presenter']='presenter.png'
        s=self.job['sections'][0];s['screen']['file']='screen.mp4'
        s['captions']=[{'start':0,'end':1,'text':'실제 화면 확인'}]
        self.p=self.r/'job.json';pipeline.save(self.p,self.job)

    def test_two_chapters_keep_center_screen_and_presenter(self):
        from PIL import Image
        s=copy.deepcopy(self.job['sections'][0]);s.update(id='page',title='두 번째 단계')
        s['screen'].update(file='page.png',kind='image');s['audio'].update(mode='file',file='voice.wav')
        s['captions']=[{'start':0,'end':.9,'text':'공식 안내'}]
        self.job['sections'].append(s);pipeline.save(self.p,self.job)
        target=lecture.render(self.p,self.r/'out')
        d=pipeline.read(target.parent/'manifest.json')
        self.assertTrue(d['qa']['passed'])
        self.assertEqual(d['status'],'awaiting_review')
        self.assertEqual(d['presenter_mode'],'still_image')
        self.assertEqual(d['chapters'][1]['start'],2)
        self.assertIn('00:00:02,000',(target.parent/'subtitles.srt').read_text(encoding='utf8'))
        im=Image.open(target.parent/'cover.png')
        red=im.getpixel((320,180));cyan=im.getpixel((550,270))
        self.assertGreater(red[0],200);self.assertLess(red[1],30)
        self.assertGreater(cyan[1],200);self.assertLess(cyan[0],30)
        self.assertAlmostEqual(media.probe(target)['duration'],3,delta=.08)
        with self.assertRaises(FileExistsError):lecture.render(self.p,target.parent)

    def test_missing_voice_and_short_screen_stop_before_render(self):
        s=self.job['sections'][0];s['audio'].update(mode='file',file='missing.wav')
        pipeline.save(self.p,self.job)
        with self.assertRaises(FileNotFoundError):lecture.render(self.p,self.r/'out')
        self.assertFalse((self.r/'out').exists())
        s['audio'].update(mode='source',file=None);s['duration']=10
        pipeline.save(self.p,self.job)
        with self.assertRaisesRegex(ValueError,'too short'):lecture.render(self.p,self.r/'out')

    def test_captions_and_picture_share_one_speed(self):
        self.job['output']['speed']=2
        pipeline.save(self.p,self.job)
        target=lecture.render(self.p,self.r/'out')
        self.assertIn('00:00:00,500',(target.parent/'subtitles.srt').read_text(encoding='utf8'))
        self.assertAlmostEqual(media.probe(target)['duration'],1,delta=.08)

    def test_seek_selects_later_picture_without_decoding_full_lecture(self):
        from PIL import Image
        media.run(['ffmpeg','-v','error','-f','lavfi','-i','color=c=red:s=180x320:r=30:d=1',
                   '-f','lavfi','-i','color=c=blue:s=180x320:r=30:d=1',
                   '-filter_complex','[0:v][1:v]concat=n=2:v=1:a=0[v]',
                   '-map','[v]','-c:v','libx264',self.r/'two.mp4'])
        s=self.job['sections'][0];s['screen'].update(file='two.mp4',start=1,end=2)
        s['audio']['mode']='none'
        pipeline.save(self.p,self.job)
        target=lecture.render(self.p,self.r/'out')
        pixel=Image.open(target.parent/'cover.png').getpixel((320,180))
        self.assertGreater(pixel[2],200);self.assertLess(pixel[0],30)
        self.assertAlmostEqual(media.probe(target)['duration'],1,delta=.08)


if __name__=='__main__':unittest.main()
