"""Image import, whole-exam export and PDF validation, always in a bounded child process."""
import json
from pathlib import Path
import re
import sys
from PIL import Image, ImageOps
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

LIMIT = 100 * 1024 * 1024


def verify(file, expected):
    import pypdfium2 as pdf
    with pdf.PdfDocument(file) as doc:
        if len(doc) != expected or not expected:
            raise ValueError()


class InvalidImage(ValueError):
    pass


def convert(files, target):
    from pillow_heif import register_heif_opener
    register_heif_opener()
    if not 1 <= len(files) <= 200 or sum(p.stat().st_size for p in files) > LIMIT:
        raise ValueError()
    canvas = Canvas(str(target), pageCompression=1)
    for number, file in enumerate(files, 1):
        try:
            with Image.open(file) as src:
                w,h = src.size
                if (src.format not in ('JPEG','PNG','TIFF','WEBP','HEIF') or getattr(src,'n_frames',1)!=1 or
                        min(w,h)<16 or max(w,h)>16384 or max(w,h)>=12*min(w,h) or w*h>64000000):
                    raise ValueError()
                image = ImageOps.exif_transpose(src)
                w,h = image.size
                size = min(6500,4096*w//h) if w>h else 4096
                image.thumbnail((size,size), Image.Resampling.LANCZOS)
                if 'A' in image.getbands() or 'transparency' in image.info:
                    rgba = image.convert('RGBA')
                    image = Image.new('RGB',rgba.size,'white')
                    image.paste(rgba,mask=rgba.getchannel('A'))
                image = image.convert('RGB')
                width,height = [x*72/300-.001 for x in image.size]
                canvas.setPageSize((width,height))
                if src.format in ('JPEG','WEBP','HEIF'):
                    from io import BytesIO
                    encoded = BytesIO()
                    image.save(encoded,'JPEG',quality=94)
                    encoded.seek(0)
                    image = encoded
                canvas.drawImage(ImageReader(image),0,0,width,height)
                canvas.showPage()
        except (OSError,ValueError,Image.DecompressionBombError) as exc:
            raise InvalidImage(f'无法读取第 {number} 张原卷图片，请检查格式、大小和内容。') from exc
    canvas.save()
    if target.stat().st_size > LIMIT:
        raise ValueError()
    verify(target,len(files))


def export(home, ids, target):
    if (not isinstance(ids,list) or not ids or not all(isinstance(i,str) and re.fullmatch('[a-f0-9]{20}',i)
                                                       for i in ids) or len(set(ids))!=len(ids)):
        raise ValueError()
    home = home.resolve(strict=True)
    if target.resolve().is_relative_to(home) or target.exists():
        raise ValueError()
    def regular(file, limit):
        if file.resolve(strict=True)!=file or not file.is_file() or not 0<file.stat().st_size<=limit:
            raise ValueError()
        return file
    def metadata(key):
        return json.loads(regular(home/'papers'/key/'page.json',1024**2).read_bytes())
    group = metadata(ids[0])['group']
    if group not in ids:
        raise ValueError()
    archive = home/'archive.json'
    if archive.exists() and group in json.loads(regular(archive,LIMIT).read_bytes()).get('deleted',{}):
        raise ValueError()
    pages = []
    for folder in (home/'papers').iterdir():
        if not re.fullmatch('[a-f0-9]{20}',folder.name):
            continue
        try:
            meta = metadata(folder.name)
        except (ValueError, OSError):
            if folder.name in ids:
                raise
            continue
        if meta.get('group')!=group or meta.get('stage')=='new':
            continue
        if (meta.get('id')!=folder.name or folder.name not in ids or meta.get('angle') not in (0,90,180,270)
                or meta.get('stage') not in ('local','prepared','ready')):
            raise ValueError()
        pages.append(meta)
    pages.sort(key=lambda p:p['part'])
    if [p['part'] for p in pages]!=list(range(1,len(ids)+1)):
        raise ValueError()
    canvas = Canvas(str(target),pagesize=A4,pageCompression=1)
    for page in pages:
        path = regular(home/'papers'/page['id']/'original.png',160*1024**2)
        with Image.open(path) as src:
            if (src.format!='PNG' or src.n_frames!=1 or max(src.size)>12000 or src.width*src.height>45000000):
                raise ValueError()
            image = src.rotate(-page['angle'],expand=True).convert('RGB')
            canvas.drawImage(ImageReader(image),0,0,*A4,preserveAspectRatio=True,anchor='c')
            canvas.showPage()
    canvas.save()
    verify(target,len(ids))


if __name__=='__main__':
    try:
        op=sys.argv[1]
        if op=='export':
            export(Path(sys.argv[2]),json.load(sys.stdin),Path(sys.argv[3]))
        elif op=='verify':
            verify(Path(sys.argv[2]),int(sys.argv[3]))
        elif op=='images':
            convert([Path(p) for p in sys.argv[3:]],Path(sys.argv[2]))
        else:
            sys.exit(64)
    except InvalidImage as exc:
        sys.exit(str(exc))
    except Exception:
        sys.exit('图片或 PDF 处理失败，请检查文件格式、页数和大小。')
