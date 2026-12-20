"""Exercise the native progress pipe without a scanner, OCR or network."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parent))
import engine


class ScanProgressTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(prefix='拾题进度 ')
        self.addCleanup(temp.cleanup)
        self.home=Path(temp.name)
        self.native=self.home/'capture'
        self.sample=self.home/'sample.tif'
        Image.new('RGB',(320,420),'white').save(self.sample)
        for change in (
            patch.multiple(engine,HOME=self.home,LIB=self.home/'papers',BIN=self.home/'tools'),
            patch.object(engine,'native',return_value=self.native),
            patch.object(engine,'prepare',side_effect=lambda root:engine.set_meta(root,stage='prepared'))
        ):
            change.start()
            self.addCleanup(change.stop)
        self.events=[]
        self.scanner={'scanner':'a'*64}
        self.settings=dict(id='a'*64,name='通用平板',transport='network',dpi=240,depth=8)

    def script(self,text,scan=True):
        if scan:
            text=('[ "$1" = --scan ] && [ "$2" = "'+self.scanner['scanner']+'" ] || exit 64\n'
                  "echo 'scan:settings:"+json.dumps(self.settings,ensure_ascii=False)+"'\n"+text)
        self.native.write_text('#!/bin/sh\nset -e\n'+text)
        self.native.chmod(0o700)

    def test_realtime_tiff_and_stages(self):
        self.script(r"""
printf 'scan:found\nscan:open\nscan:started\n'
printf 'private diagnostic\n' >&2
printf 'unexpected output\nscan:0\nscan:120\nscan:2'
sleep .03
printf '7\nscan:13\nscan:27\n'
i=0
until [ -f ../../delivered ]; do
    i=$((i+1))
    if [ "$i" -gt 80 ]; then exit 5; fi
    sleep .02
done
printf 'scan:88\n'
cp ../../sample.tif originals/scan.tif
printf 'scan:received\n'
""")
        def receive(s):
            self.events.append(s)
            if s.percent==27:
                (self.home/'delivered').touch()

        page=engine.scan(self.scanner,progress=receive)
        self.assertEqual(page['stage'],'prepared')
        self.assertEqual((page['source'],page['transport'],page['dpi'],page['depth']),('通用平板','network',240,8))
        self.assertNotIn(self.scanner['scanner'],json.dumps(page))
        self.assertTrue(all('240 dpi' in s for s in self.events if s.stage=='scan'))
        root=engine.get_root(page['id'])
        self.assertEqual((root/'originals/scan.tif').read_bytes(),self.sample.read_bytes())
        self.assertIn('private diagnostic',(root/'scanner.log').read_text())
        self.assertNotIn('private diagnostic',' '.join(self.events))
        self.assertTrue(all(isinstance(item,str) for item in self.events))
        self.assertEqual([s.stage for s in self.events],
            ['connect','connect','connect','scan','scan','scan','save','save','ocr','done'])
        self.assertEqual([(s.stage,s.percent) for s in self.events if s.percent is not None],
                         [('scan',27),('scan',88)])

    def test_no_driver_percent_and_file_import(self):
        self.script("printf 'scan:started\\n'\ncp ../../sample.tif originals/scan.tif\n")
        engine.scan(self.scanner,progress=self.events.append)
        self.assertTrue(all(s.percent is None for s in self.events))
        self.assertIn('scan',[s.stage for s in self.events])
        self.events.clear()
        self.native.unlink()
        engine.scan({},self.sample.read_bytes(),self.events.append)
        self.assertEqual([s.stage for s in self.events],['save','save','ocr','done'])
        self.assertTrue(all(s.percent is None for s in self.events))

    def test_error_stops_before_ocr(self):
        self.script("printf 'scan:found\\n'\nexit 2\n")
        with self.assertRaisesRegex(RuntimeError,'无法打开扫描仪'):
            engine.scan(self.scanner,progress=self.events.append)
        self.assertEqual([s.stage for s in self.events],['connect','connect'])
        self.assertEqual(engine.catalog(),[])

    def test_interrupted_scan_does_not_skip_a_page(self):
        first=engine.scan({},self.sample.read_bytes())
        self.script("cp ../../sample.tif originals/partial.tif\nexit 5\n")
        options=dict(self.scanner,group=first['id'])
        with self.assertRaisesRegex(RuntimeError,'未完成'):
            engine.scan(options)
        self.assertEqual(engine.next_part(first['id']),2)
        second=engine.scan(options,self.sample.read_bytes())
        self.assertEqual(second['part'],2)
        self.assertEqual(engine.next_part(first['id']),3)

    def test_deadline_on_partial_output_or_closed_pipe(self):
        for cmd in ["printf 'scan:5'",'exec 1>&-']:
            with self.subTest(cmd=cmd):
                self.script(cmd+'\nexec /bin/sleep 10\n')
                with self.assertRaises(subprocess.TimeoutExpired):
                    engine._capture(self.home,self.events.append,self.scanner['scanner'],timeout=.2)

    def test_list_and_check_never_allocate_or_scan(self):
        usb=dict(self.settings,transport='usb',id='b'*64,serialNumber='hidden')
        self.script(f"""
case "$1" in
--list) [ "$#" = 1 ] || [ "$2" = "{usb['id']}" ] || exit 64
  echo '{json.dumps([self.settings,usb])}' ;;
--check) [ "$2" = "{usb['id']}" ] || exit 64
  echo '{json.dumps(usb)}' ;;
*) exit 5 ;;
esac
""",scan=False)
        listing=engine.scanner_query()
        self.assertEqual([d['transport'] for d in listing],['usb','network'])
        self.assertEqual(set(listing[0]),{'name','id','transport'})
        self.assertEqual(engine.scanner_query(preferred=usb['id']),listing)
        with self.assertRaises(ValueError):
            engine.scanner_query(preferred='--scan')
        self.assertEqual(engine.scanner_query(usb['id']),dict(listing[0],dpi=240,depth=8))
        self.assertEqual(engine.catalog(),[])

    def test_offline_no_feeder_and_unsupported_color(self):
        for rc,message in ((1,'未找到所选扫描仪'),(3,'分辨率'),(6,'自动进纸'),(7,'彩色扫描')):
            with self.subTest(rc=rc):
                self.script('exit '+str(rc),scan=False)
                with self.assertRaisesRegex(RuntimeError,message):
                    engine.scan(self.scanner)
                with self.assertRaisesRegex(RuntimeError,message):
                    engine.scanner_query(self.scanner['scanner'])
                self.assertEqual(engine.catalog(),[])

    def test_missing_or_mismatched_target_fails_closed(self):
        for invalid in (None,'--list','../path','b'*63,123):
            with self.assertRaises(ValueError):
                engine.scan({'scanner':invalid})
        self.settings['id']='b'*64
        self.script("exit 0")
        with self.assertRaisesRegex(ValueError,'参数已改变'):
            engine.scan(self.scanner)
        self.assertEqual(engine.catalog(),[])

    def test_other_file_based_driver(self):
        self.settings.update(name='USB <test>',dpi=300,transport='usb')
        Image.new('RGB',(320,420),'white').save(self.home/'other.PNG')
        self.script('cp ../../other.PNG originals/image.PNG')
        page=engine.scan(self.scanner)
        self.assertEqual((page['source'],page['transport'],page['dpi']),('USB <test>','usb',300))
        self.script('cp ../../other.PNG originals/image.PNG\ncp ../../sample.tif originals/extra.tif')
        with self.assertRaisesRegex(RuntimeError,'单张平板'):
            engine.scan(self.scanner)

    def test_network_rgba_tiff_keeps_color_and_original(self):
        # The L426 network endpoint emits an extra channel on this Mac.
        self.settings.update(dpi=300)
        fixture=Image.new('RGBA',(320,420),'white')
        fixture.putpixel((11,12),(222,25,40,255))
        fixture.save(self.sample,dpi=(300,300))
        self.script('cp ../../sample.tif originals/scan.tiff')
        page=engine.scan(self.scanner)
        root=engine.get_root(page['id'])
        self.assertEqual(page['transport'],'network')
        with Image.open(root/'originals/scan.tiff') as original:
            self.assertEqual(original.mode,'RGBA')
        with Image.open(root/'original.png') as working:
            self.assertEqual(working.mode,'RGB')
            self.assertEqual(working.getpixel((11,12)),(222,25,40))
