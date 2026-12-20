"""Offline matching checks with synthetic scans and in-memory PDF thumbnails."""
import base64
from io import BytesIO
from pathlib import Path
import random
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import engine
import pairing


def _page(seed):
    image = Image.new('RGB', (420, 596), 'white')
    draw, rng = ImageDraw.Draw(image), random.Random(seed)
    for y in range(78, 521, 56):
        x = rng.randint(38, 218)
        y += rng.randint(-18, 18)
        draw.rectangle((x, y, x+128, y+19), outline='black', width=3)
        draw.line((x, y+30, x+rng.randint(40, 131), y+30), fill='black', width=5)
        draw.ellipse((x+137, y, x+155, y+18), fill='black')
    return image


def _pdf(images, rotation=0, split=False):
    pages = []
    step = 2 if split else 1
    for i in range(0, len(images), step):
        raw = Image.new('RGB', (420*step, 596), 'white')
        for j in range(step):
            raw.paste(images[i+j], (420*j, 0))
        page = raw.rotate(rotation, expand=True)
        w, h = page.size
        page.thumbnail((200, 280), Image.Resampling.LANCZOS)
        buf = BytesIO()
        page.save(buf, 'JPEG', quality=84)
        thumb = 'data:image/jpeg;base64,' + base64.b64encode(buf.getvalue()).decode('ascii')
        pages.append(dict(width=w, height=h, thumb=thumb))
    return dict(count=len(pages), pages=pages)


class PairingTests(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        root = Path(home.name)
        override = patch.multiple(engine, HOME=root, LIB=root/'papers', BIN=root/'tools')
        override.start()
        self.addCleanup(override.stop)
        self.images = [_page(i) for i in range(4)]
        self.ids = []
        for i, image in enumerate(self.images):
            folder = engine.allocate('样卷', group=self.ids[0] if self.ids else None)
            self.ids.append(folder.name)
            cropped = image.crop((30, 56, 400, 570))
            ImageDraw.Draw(cropped).line((42, 160, 235, 253), fill='red', width=4)
            cropped.save(folder / ('preview.jpg' if i else 'body.png'))
            engine.set_meta(folder, stage='prepared', body='a'*64)
        engine.set_meta(engine.allocate('另一份'), stage='prepared', body='b'*64)

    def test_rotated_spread(self):
        other=next(p for p in engine.LIB.iterdir() if p.name not in self.ids)
        (other/'page.json').write_bytes(b'{')
        result = pairing.suggest(self.ids[2], _pdf(self.images, 90, True))
        self.assertEqual(result, dict(rotation=90, layout='spread', matches=[
            dict(id=key, number=i//2+1, half='left' if i%2 == 0 else 'right')
            for i, key in enumerate(self.ids)]))

    def test_booklet(self):
        pages = [self.images[i] for i in (3, 0, 1, 2)]
        result = pairing.suggest(self.ids[0], _pdf(pages, 0, True))
        self.assertEqual((result['rotation'], result['layout']), (0, 'book'))
        self.assertEqual([(p['number'], p['half']) for p in result['matches']],
                         [(1, 'right'), (2, 'left'), (2, 'right'), (1, 'left')])

    def test_reordered_single_pages(self):
        pages = [self.images[i] for i in (2, 0, 3, 1)]
        result = pairing.suggest(self.ids[1], _pdf(pages, 180))
        self.assertEqual((result['rotation'], result['layout']), (180, 'full'))
        self.assertEqual([p['number'] for p in result['matches']], [2, 4, 1, 3])

    def test_mismatch_or_duplicate_declines_to_guess(self):
        for pages in (self.images[:3], [self.images[0]]*4, self.images[:3]+[_page(20)]):
            self.assertIsNone(pairing.suggest(self.ids[0], _pdf(pages)))
        data = _pdf(self.images)
        data['pages'][0]['thumb'] = 'invalid'
        self.assertIsNone(pairing.suggest(self.ids[0], data))
