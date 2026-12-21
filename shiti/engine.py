"""Local single-user acquisition and processing. Page IDs never contain path components."""
import json
import os
import hashlib
from functools import lru_cache
from pathlib import Path
import re
from datetime import datetime
import secrets
import platform_io as host
import stat
import subprocess
import sys
import tempfile
import time
import shutil
from PIL import Image, ImageOps, UnidentifiedImageError
import paper_history
import page_health
import page_tx
import archive_guard
import ai_tasks

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
sys.path.insert(0, str(BASE / 'ai'))
import analyze

REQUIRE_HOME = os.environ.get('SHITI_REQUIRE_HOME')=='1'
_location = os.environ.get('SHITI_HOME')
if REQUIRE_HOME and (not _location or not Path(_location).is_absolute() or Path(_location).is_symlink()):
    raise RuntimeError('所选资料目录无效，请重新选择。')
DEFAULT_HOME = host.LOCAL/'Library' if host.WINDOWS else Path.home()/'Library/Application Support/拾题'
HOME = Path(_location or DEFAULT_HOME).resolve()
LIB = HOME/'papers'
BIN = HOME/'tools'

def ensure_storage():
    if REQUIRE_HOME:
        archive=HOME/'archive.json'
        if (not HOME.is_dir() or not LIB.is_dir() or not (archive.is_file() or (HOME/archive_guard.HISTORY).is_dir())
                or archive.is_symlink() or (HOME/'service.lock').is_symlink()):
            raise RuntimeError('所选资料库不完整，请检查目录与磁盘连接。')
    for path in (HOME, LIB, BIN):
        if host.redirected(path):
            raise RuntimeError('拾题的本机资料路径已改变，请退出后检查资料文件夹。')
        if REQUIRE_HOME and path!=BIN:continue
        if host.WINDOWS and not REQUIRE_HOME and path==HOME and not path.exists():
            host.private_directory(path)
        else:
            path.mkdir(parents=not REQUIRE_HOME, exist_ok=True, mode=0o700)

ensure_storage()

def write(file, obj):
    content = json.dumps(obj, ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()
    if host.WINDOWS:
        return host.write_private(file, content)
    with tempfile.NamedTemporaryFile(dir=file.parent,delete=False) as f:
        f.write(content)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name,file)

def read(file):
    return json.loads(file.read_bytes())

@lru_cache(maxsize=1)
def _hidden_at(path, version):
    # Retain only page IDs. Each atomic archive replacement invalidates this lookup.
    return paper_history.hidden_ids(read(path))

def hidden_pages():
    path=LIB.parent/'archive.json'
    try:
        info=path.stat()
    except FileNotFoundError:
        return frozenset()
    return _hidden_at(path,(info.st_dev,info.st_ino,info.st_ctime_ns,info.st_size))

def _page_root(ident):
    if not isinstance(ident,str) or not re.fullmatch(r'[0-9a-f]{20}',ident):
        raise ValueError('无效的试卷编号')
    root = LIB/ident
    if LIB.is_symlink() or root.is_symlink() or any((root/item).is_symlink() for item in ('page.json','originals','deepseek')):
        raise ValueError('试卷资料包含符号链接，请检查资料库。')
    if not (root/'page.json').is_file():
        raise ValueError('未找到这页试卷')
    return root

def get_root(ident):
    root=_page_root(ident)
    if ident in hidden_pages():
        raise ValueError('试卷已删除，请先在「历史已删除」中恢复。')
    return root

def archived_page(ident):
    """A broken recognition result must not make the entire catalog unreadable on restore."""
    root=_page_root(ident)
    page=read(root/'page.json')
    if page.get('stage')=='ready':
        page_health.ready_summary(page,root)
    return page

def set_meta(root,*,destination=None,**kw):
    path = root/'page.json'
    data = read(path)
    if any(k in kw and kw[k]!=data.get(k) for k in ('teacher','body')):
        data.pop('autoMatch',None)
    data.update(kw)
    write(destination or path,data)
    if destination is None and root.parent==LIB and kw.get('stage') in ('local','prepared','ready'):
        remember_pages([data])
    return data

def allocate(title='',subject='数学',size='A4',part=1,group=None,**_):
    ensure_storage()
    ident=secrets.token_hex(10)
    if subject not in ('数学','语文','英语') or size not in ('A4','A3'):
        raise ValueError('学科或试卷规格无效')
    part=int(part)
    if group:
        parent=read(get_root(group)/'page.json')
        group=parent['group']
        part=next_part(group)
        title,subject,size=parent['title'],parent['subject'],parent['size']
    elif part!=1:
        raise ValueError('请先扫描第一页')
    root=LIB/ident
    root.mkdir(mode=0o700)
    (root/'originals').mkdir(mode=0o700)
    now=datetime.now()
    title=str(title).strip()[:60] or now.strftime('%m月%d日')+subject+'试卷'
    write(root/'page.json',dict(id=ident,title=title,subject=subject,size=size,part=part,
        group=group or ident,date=now.date().isoformat(),created=now.isoformat(),stage='new'))
    return root

def _index_digest(rows):
    return hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest()


def page_owners():
    """Local last-known membership, never a source of editable page content."""
    path=LIB.parent/'.page-index.json'
    try:
        if path.is_symlink() or not path.is_file():
            return {}
        index=read(path)
        rows=index['pages']
        if not isinstance(rows,dict) or _index_digest(rows)!=index['digest']:
            return {}
        for ident,(group,part) in rows.items():
            if (not re.fullmatch('[a-f0-9]{20}',ident) or not re.fullmatch('[a-f0-9]{20}',group)
                    or type(part) is not int or part<1):
                return {}
        return rows
    except page_health.BROKEN:
        return {}


def remember_pages(pages):
    with page_tx.LOCK:
        path=LIB.parent/'.page-index.json'
        if path.is_symlink():return
        rows=page_owners()
        # Committed pages never change group or part in this version.
        changed=False
        for page in pages:
            if page['stage']!='new' and page['id'] not in rows:
                rows[page['id']]=[page['group'],page['part']]
                changed=True
        if changed:
            try:
                write(path,dict(pages=rows,digest=_index_digest(rows)))
            except OSError:
                # Losing this optional cache can only make a later operation
                # more restrictive. It must not undo a successful acquisition.
                pass


def page_ids(saved,owners):
    return ({p.name for p in LIB.iterdir() if re.fullmatch('[a-f0-9]{20}',p.name)}
            | set(saved) | set(owners)) - hidden_pages()


def catalog(group=None):
    """Read a complete group. Never infer ownership or page order from gaps."""
    if not group and not LIB.exists() and not REQUIRE_HOME:return []
    owners=page_owners()
    saved=archive_guard.load(LIB.parent/'archive.json')['data'].get('pages',{})
    pages=[]
    for ident in page_ids(saved,owners):
        prior=owners.get(ident)
        try:
            page=page_health.metadata(_page_root(ident))
        except page_health.BROKEN:
            if group and prior and prior[0]!=group:
                continue
            raise ValueError('有页面资料损坏，无法确认这份试卷是否完整。请先在试卷管理核对异常页。') from None
        if prior and (prior!=[page['group'],page['part']] or page['stage']=='new'):
            if group and group not in (prior[0],page['group']):continue
            raise ValueError('试卷归属或页码与原记录不一致，请核对资料库。')
        if not group or page['group']==group:
            pages.append(page)
    remember_pages(pages)
    return sorted(pages,key=lambda p:p['created'],reverse=True)

def next_part(group):
    # An interrupted capture may retain a partial image for recovery. It is
    # not yet a visible page and must not reserve a number on the next scan.
    if not group:return 1
    return 1+max((p['part'] for p in catalog(group) if p['stage']!='new'),default=0)

def native(name):
    components={'vision':(BASE/'ai/vision.swift','本地 OCR'),
                'capture':(HERE/'capture.m','扫描'),
                'original-images':(HERE/'OriginalImages.swift','原卷图片处理')}
    if name not in components:
        raise ValueError('不支持的本机组件。')
    bundled=BASE/'bin'/name
    if bundled.is_file():
        if not os.access(bundled,os.X_OK):
            raise RuntimeError('应用内的本机组件无法运行，请重新安装拾题。')
        return bundled
    target=BIN/name
    src,label=components[name]
    if not src.is_file():
        raise RuntimeError(f'应用中缺少{label}组件，请重新安装拾题。')
    inputs=[src,HERE/'ScannerDescriptor.h'] if name=='capture' else [src]
    if not target.is_file() or any(target.stat().st_mtime_ns<f.stat().st_mtime_ns for f in inputs):
        compiler=(['/usr/bin/clang','-fobjc-arc','-framework','Foundation','-framework','ImageCaptureCore']
                  if name=='capture' else ['/usr/bin/swiftc'])
        tmp=target.with_suffix('.'+secrets.token_hex(5))
        result=subprocess.run(compiler+[str(src),'-o',str(tmp)],capture_output=True,timeout=180)
        if result.returncode:
            raise RuntimeError(f'无法编译{label}组件，请检查 Xcode 命令行工具。')
        tmp.chmod(0o700)
        tmp.replace(target)
    return target

class ScanProgress(str):
    """Keep legacy status callbacks string-compatible while reporting actual scan state."""
    def __new__(cls,message,stage,percent=None):
        value=super().__new__(cls,message)
        value.stage=stage
        value.percent=percent
        return value

_SCAN_ERRORS={
    1:'未找到所选扫描仪。请检查电源、USB 或局域网连接，再刷新设备列表。',
    2:'无法打开扫描仪。请退出占用它的程序，再用「图像捕捉」检查连接。',
    3:'无法按平板尺寸选择合适的分辨率。请用「图像捕捉」扫描后导入图片。',
    4:'扫描超过时限，请检查设备和网络连接。',
    5:'扫描未完成，请检查设备后重试。',
    6:'此设备没有可用的平板扫描单元。拾题暂不支持自动进纸，请改用玻璃平板或导入图片。',
    7:'设备无法进行彩色扫描。请检查「图像捕捉」中的色彩设置，以便保留红笔标记。',
    8:'扫描仪尚未就绪，请检查是否被占用，或在「图像捕捉」中确认平板可用。',
}

def _scanner_id(value):
    if not isinstance(value,str) or not re.fullmatch('[a-f0-9]{64}',value):
        raise ValueError('请刷新设备列表，选择一台扫描仪。')
    return value

def _scanner_info(item,target=None):
    if not isinstance(item,dict) or item.get('transport') not in ('usb','network','local') or not isinstance(item.get('name'),str):
        raise ValueError('扫描设备信息无效，请重新搜索。')
    name=re.sub(r'[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]',' ',item['name']).strip()
    result=dict(id=_scanner_id(item.get('id')),name=name[:128] or '扫描仪',transport=item['transport'])
    if target is not None:
        dpi,depth=item.get('dpi'),item.get('depth')
        if result['id']!=target or type(dpi) is not int or not 1<=dpi<=12000 or depth not in (8,16):
            raise ValueError('扫描设备或参数已改变，请重新检测。')
        result.update(dpi=dpi,depth=depth)
    return result

def mock_scanner():
    # Only the launcher may select a test source. Never read this from an archive.
    return os.environ.get('SHITI_MOCK_SCANNER') == '1' and (host.WORKERS/'mock_capture.py').is_file()


def capture_command():
    if mock_scanner():
        return [sys.executable, '-I', '-B', '-X', 'utf8', str(host.WORKERS/'mock_capture.py')]
    if host.WINDOWS:
        if os.environ.get('SHITI_SCANNER_BACKEND') == 'twain':
            return [sys.executable, '-I', '-B', '-X', 'utf8', str(host.WORKERS/'twain_capture.py')]
        return [str(BASE/'bin'/'Capture.exe')]
    return [str(native('capture'))]


def scanner_query(target=None,*,preferred=None):
    # Enumeration never opens sessions. The optional check configures only the
    # selected flatbed, without requesting a scan or allocating a page.
    args=['--list'] if target is None else ['--check',_scanner_id(target)]
    if target is None and preferred is not None:args.append(_scanner_id(preferred))
    result=subprocess.run([*capture_command(),*args],stdin=subprocess.DEVNULL,
                          capture_output=True,timeout=10 if target is None else 26)
    if result.returncode:
        raise RuntimeError(_SCAN_ERRORS.get(result.returncode,'无法检测扫描仪，请重试。'))
    try:
        info=json.loads(result.stdout)
    except (UnicodeError,ValueError):
        raise RuntimeError('无法读取扫描仪信息，请重试。') from None
    if target is not None:return _scanner_info(info,target)
    if not isinstance(info,list):raise ValueError('无法读取扫描仪列表。')
    return sorted((_scanner_info(d) for d in info),key=lambda d:(d['transport']!='usb',d['name'],d['id']))

_SCAN_EVENTS={
    b'scan:found': ScanProgress('已找到扫描仪，正在打开设备','connect'),
    b'scan:open': ScanProgress('已连接，正在准备平板扫描','connect'),
    b'scan:initializing': ScanProgress('扫描仪正在预热','connect'),
    b'scan:warming': ScanProgress('扫描仪正在预热','scan'),
    b'scan:received': ScanProgress('已收到扫描原件，正在保存到本机','save'),
}

def _capture(root,progress,scanner,timeout=145):
    # Only allowlisted messages can reach the UI. Use a single deadline for
    # partial lines, a wedged driver, or a child that closes stdout but hangs.
    command=[*capture_command(),'--scan',_scanner_id(scanner)]
    settings=None
    message='正在进行彩色扫描'
    with (root/'scanner.log').open('wb') as log, subprocess.Popen(
            command,cwd=root,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=log) as child:
        deadline=time.monotonic()+timeout
        pending=b''
        last=0
        try:
            for chunk in host.pipe_chunks(child,deadline,timeout):
                *lines,pending=(pending+chunk).split(b'\n')
                if len(pending)>2048:pending=b'?'
                for line in lines:
                    line=line.rstrip(b'\r')
                    if line in _SCAN_EVENTS:
                        progress(_SCAN_EVENTS[line])
                    elif line.startswith(b'scan:settings:'):
                        settings=_scanner_info(json.loads(line.split(b':',2)[2]),scanner)
                        message=f"正在进行 {settings['dpi']} dpi 彩色扫描"
                    elif line==b'scan:started':
                        progress(ScanProgress(message,'scan'))
                    elif re.fullmatch(rb'scan:[0-9]{1,3}',line):
                        percent=int(line[5:])
                        if last<percent<=100:
                            last=percent
                            progress(ScanProgress(message,'scan',percent))
            rc=child.wait(timeout=max(0,deadline-time.monotonic()))
        except BaseException:
            child.kill()
            raise
    if rc:raise RuntimeError(_SCAN_ERRORS.get(rc,'扫描失败，请检查设备。'))
    if not settings:raise RuntimeError('未收到扫描参数，请重新检测设备。')
    return settings

def _original_files(root):
    folder=root/'originals'
    if folder.is_symlink():raise ValueError('原件目录异常。')
    if not folder.is_dir():return []
    return [p for p in folder.iterdir() if (p.name=='import' or p.suffix.lower() in ('.tif','.tiff','.png','.jpg','.jpeg','.webp'))
            and not p.is_symlink() and p.is_file()]

def acquire(root,upload=None,progress=lambda s:None,scanner=None):
    extra={}
    if upload is None:
        settings=_capture(root,progress,scanner)
        files=_original_files(root)
        if len(files)!=1:raise RuntimeError('未收到单张平板扫描原件，请检查设备。')
        file=files[0]
        source=settings['name']
        extra=dict(transport=settings['transport'],dpi=settings['dpi'],depth=settings['depth'])
    else:
        file=root/'originals'/'import'
        file.write_bytes(upload)
        source='导入图片'
    progress(ScanProgress('正在保存原件并生成预览','save'))
    file.chmod(0o600)
    im=read_input(file, require_color=host.WINDOWS and upload is None)
    im.save(root/'original.png')
    preview(im,root/'original.jpg')
    set_meta(root,source=source,stage='local',dimensions=list(im.size),angle=0,**extra)

def read_input(file, *, require_color=False):
    try:
        with Image.open(file) as src:
            if src.format not in ('JPEG','PNG','TIFF','WEBP') or max(src.size)>12000 or src.width*src.height>45000000 or getattr(src,'n_frames',1)!=1:
                raise ValueError('请导入单页的 JPEG、PNG、TIFF 或 WebP 图片，最大 4500 万像素。')
            if require_color and src.mode not in ('RGB','RGBA'):
                raise ValueError('扫描仪没有返回彩色原件，请检查驱动的彩色设置。')
            im=ImageOps.exif_transpose(src).convert('RGB')
    except (UnidentifiedImageError,Image.DecompressionBombError) as exc:
        raise ValueError('无法打开图片，请检查格式及大小。') from exc
    im.info.clear()
    return im

def preview(im,file):
    im=im.copy()
    im.thumbnail((1500,1800),Image.Resampling.LANCZOS)
    im.save(file,format='JPEG',quality=90)

def pixel_rect(rect,im):
    if not isinstance(rect,list) or len(rect)!=4 or not all(isinstance(x,(float,int)) and 0<=x<=1 for x in rect):
        raise ValueError('请在整页范围内选择正文')
    x,y,r,b=[round(a*d) for a,d in zip(rect,im.size*2)]
    if min(r-x,b-y)<100:
        raise ValueError('所选范围太小，请重新选择')
    return (x,y,r,b)

def publish(root,folder,names,*,remove=(),**fields):
    meta=set_meta(root,destination=folder/'page.json',**fields)
    changes=[(root/n,folder/n) for n in names]
    changes.extend((root/n,None) for n in remove)
    changes.append((root/'page.json',folder/'page.json'))
    page_tx.commit(LIB.parent,changes)
    return meta


def recrop_teacher(root,stage,meta,body,angle,names):
    """Only publish a replacement alignment alongside the body it belongs to."""
    linked=meta.get('teacher')
    if not linked or body and body==meta.get('body') and not linked.get('pendingAlignment'):
        return linked
    base=linked.get('alignedAtAngle',meta.get('angle',0))
    pending=dict(linked,pendingAlignment=True,alignedAtAngle=base)
    if not body:
        return pending
    import teacher
    delta=(angle-base)%360
    rotation=(linked.get('rotation',0)+delta)%360
    half=linked.get('half','full')
    if half!='full':
        # Left/right are measured after rotation. A quarter turn would
        # require a top/bottom split that the original mapping cannot express.
        if delta in (90,270):
            return pending
        if delta==180:
            half='right' if half=='left' else 'left'
    try:
        source=root/'teacher.pdf'
        if source.is_symlink() or not source.is_file():
            return pending
        sha=analyze.digest(source)
        if linked.get('pdfSha',sha)!=sha:
            return pending
        number=linked.get('number',1)
        count=teacher.render(source,number,stage/'pdf.png',half,rotation)
        result=teacher.align(stage/'body.png',stage/'pdf.png',stage/'aligned.png')
        if not result.get('reliable'):
            return pending
        result.update(number=number,count=count,half=half,rotation=rotation,version=secrets.token_hex(6),
                      pdfSha=sha,alignedSha=analyze.digest(stage/'aligned.png'))
        if linked.get('kind'):
            result['kind']=linked['kind']
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):
        return pending
    names.extend(['pdf.png','aligned.png'])
    return result


def prepare(root,rect=None,angle=0):
    meta=read(root/'page.json')
    if meta['stage']=='ready' or (root/'deepseek/prediction.json').exists():
        raise ValueError('本页已有识别结果，请另建一页再裁切。')
    if angle not in (0,90,180,270):
        raise ValueError('旋转角度无效')
    with Image.open(root/'original.png') as source:
        im=source.rotate(-angle,expand=True)
    with tempfile.TemporaryDirectory(dir=LIB.parent) as work:
        p=Path(work)
        if not host.WINDOWS:
            (p/'vision').symlink_to(native('vision'))
        file=p/'input.png'
        if rect:
            box=pixel_rect(rect,im)
            im.crop(box).save(file)
            analyze.prepare(file,p,True)
        else:
            im.save(file)
            try:
                analyze.prepare(file,p)
                box=read(p/'body-ocr.json')['bounds']
            except (ValueError,IndexError):
                preview(im,p/'original.jpg')
                return publish(root,p,['original.jpg'],stage='local',angle=angle,rect=[0,0,1,1],body=None,
                     warning='未能自动定位正文。请手动框选不含个人信息的题目区域。',
                     teacher=recrop_teacher(root,p,meta,None,angle,[]))
        info=read(p/'body-ocr.json')
        info['bounds']=box
        with Image.open(p/'body.png') as body:
            preview(body,p/'preview.jpg')
            sz=list(body.size)
        preview(im,p/'original.jpg')
        write(p/'body-ocr.json',info)
        warning='' if len(info['rows'])>=2 else '正文文字很少，请先检查试卷是否放置正确。'
        names=['original.jpg','preview.jpg','body.png','body-ocr.json']
        linked=recrop_teacher(root,p,meta,info['sha256'],angle,names)
        return publish(root,p,names,
            stage='prepared',angle=angle,rect=[v/d for v,d in zip(box,im.size*2)],
            body=info['sha256'],ocr=len(info['rows']),shape=sz,teacher=linked,warning=warning)

def scan(options,upload=None,progress=lambda s:None):
    scanner=_scanner_id(options.get('scanner')) if upload is None else None
    root=allocate(**options)
    progress(ScanProgress('正在查找所选扫描仪','connect') if upload is None else
             ScanProgress('正在读取本机图片','save'))
    try:
        acquire(root,upload,progress=progress,scanner=scanner)
    except Exception:
        if (root.is_dir() and not _original_files(root) and not (root/'original.png').exists()
                and not any((root/'originals').iterdir())):
            shutil.rmtree(root)
        raise
    progress(ScanProgress('正在用本地 OCR 定位正文，排除卷头并核对文字' if host.WINDOWS else '正在用 Apple Vision 定位正文，排除卷头并核对文字','ocr'))
    page=prepare(root)
    if upload is None and mock_scanner() and page['stage']=='prepared':
        subprocess.run([*capture_command(),'--fixture'], cwd=root, stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15, check=True)
    progress(ScanProgress('已保存，请检查正文范围','done'))
    return page

def prompt_key():
    if host.WINDOWS:
        raise RuntimeError('请从拾题桌面应用打开并设置 API Key。')
    # Keep the secret entirely outside the web page, command arguments, and logs.
    result=subprocess.run(['/usr/bin/osascript','-e','''tell current application
    activate
    set reply to display dialog "请输入 DeepSeek API Key。仅发送核对后的试题正文图片，按实际用量计费。密钥仅供本次识别使用，不保存到文件。" with title "拾题 · 识别试卷" default answer "" with hidden answer buttons {"取消","开始识别"} default button "开始识别" cancel button "取消"
    return text returned of reply
end tell'''],capture_output=True,text=True)
    if result.returncode and '-128' not in result.stderr:
        raise RuntimeError('未能打开 Mac 保密输入框。试卷和本地 OCR 已保留，可稍后继续识别。')
    if result.returncode or not result.stdout.strip():
        raise ValueError('已取消。试卷和本地 OCR 已保留，可稍后继续识别。')
    return result.stdout.strip()

def desktop_key(channel):
    """Ask the desktop host once per uncached request. The server admits one job at a time."""
    failure='无法读取 DeepSeek API Key，请在「系统设置」中填写或更换后重试。'
    try:
        if channel.write(b'K')!=1:
            raise OSError
        line=channel.readline(8192)
        if not line.endswith(b'\n'):
            # Do not treat the tail of an oversized frame as a future credential.
            channel.close()
            raise OSError
        reply=json.loads(line.decode('utf-8'))
    except (OSError,ValueError,RecursionError):
        # Parsing exceptions can include the original input. Never return them to HTTP.
        raise RuntimeError('无法读取 DeepSeek API Key，请重新打开拾题，在「系统设置」中检查后重试。') from None
    if isinstance(reply,dict) and len(reply)==1:
        if reply.get('cancelled') is True:
            raise ValueError('已取消识别。试卷和本地 OCR 已保留，可稍后重试。')
        key=reply.get('key')
        if isinstance(key,str) and re.fullmatch(r'[!-~]+',key):
            return key
    raise RuntimeError(failure)

def recognition_key(progress,key_channel):
    if key_channel is not None:
        progress('正在读取 DeepSeek API Key，请留意拾题的密码输入框')
        import cloud_vault
        with cloud_vault.channel_lock:
            return desktop_key(key_channel)
    key=os.environ.get('DEEPSEEK_API_KEY','').strip()
    if not key:
        progress('等待在 Mac 系统的保密输入框中输入 DeepSeek API Key')
        key=prompt_key()
    return key

def check_original(root,page,version,sha):
    """Bind opt-in to the exact aligned crop, including on old attachments."""
    if (page.get('teacher') or {}).get('pendingAlignment'):
        raise ValueError(f'第 {page["part"]} 页原卷待重新对齐，请在「管理原卷」调整位置或移除关联。')
    if version is None and sha is None:
        return None
    teacher=page.get('teacher') or {}
    source=root/'aligned.png'
    expected=teacher.get('alignedSha') or sha
    if (not isinstance(version,str) or not version or teacher.get('version')!=version
            or (sha is not None and sha!=expected) or not expected
            or root.is_symlink() or source.is_symlink() or not source.is_file()
            or analyze.digest(source)!=expected):
        raise ValueError(f'第 {page["part"]} 页原版正文已变化或缺失，请重新核对。')
    return expected


def recognition_cache(root,page):
    import recognize
    cache=root/'deepseek/prediction.json'
    if cache.exists():
        return cache
    return recognize.recovery(root,page['body'],page['subject'])


def check_retry(root,page,retry,local_only=False):
    cache=recognition_cache(root,page)
    if not cache:
        if local_only:
            raise ValueError('本机识别结果已变化，请重新核对。本次没有发送。')
        ai_tasks.check(root,'recognize',ai_tasks.identity(page['body'],page['subject']),retry)
    return cache


def identify(ident,sha,progress=lambda s:None,*,key_channel=None,key_provider=None,
             original_version=None,original_sha=None,retry=None,local_only=False):
    import recognize
    root=get_root(ident)
    page=read(root/'page.json')
    if page['stage']=='ready':
        return page
    if page['stage']!='prepared' or not sha or page['body']!=sha or analyze.digest(root/'body.png')!=sha:
        raise ValueError('正文已变化，请重新预览核对。')
    approved=check_original(root,page,original_version,original_sha)
    key=None
    def get_key():
        nonlocal key
        if key is None:
            key=key_provider() if key_provider else recognition_key(progress,key_channel)
        return key

    cache=check_retry(root,page,retry,local_only)
    try:
        if cache:
            progress('正在校验本页已有结果并恢复排版')
        else:
            get_key()
            progress('正在用 DeepSeek 识别题目，再以本地 OCR 和红笔笔画复核')
        with tempfile.TemporaryDirectory(dir=LIB.parent) as work:
            stage=Path(work)
            recognize.run(root,key or '',page['subject'],cached=cache,destination=stage/'deepseek')
            info=read(stage/'deepseek/review.json')
            qs=info['questions']
            if page!=read(root/'page.json') or analyze.digest(root/'body.png')!=sha:
                raise ValueError('识别期间试卷已变化，请重新核对。')
            # Preserve the original paid response even if publishing fails.
            names=['deepseek/'+n for n in (*page_health.RESULTS,'prediction.json')]
            ready=publish(root,stage,names,stage='ready',model=info['run']['model'],usage=info['run']['usage'],
                elapsed=info['run']['elapsed'],total=len(qs),selected=sum(q['status']!='none' for q in qs),
                uncertain=sum(q['status']=='uncertain' for q in qs))
        ai_tasks.mark(root,'recognize',ai_tasks.identity(sha,page['subject']),'done',info['run'])
        if not approved or not ready['selected']:
            return ready
        try:
            import source_ai
            progress(ScanProgress('已保存错题，正在逐题匹配原版正文','compare'))
            if ready['body']!=sha or analyze.digest(root/'body.png')!=sha:
                raise ValueError('扫描正文已变化，请重新核对。')
            check_original(root,ready,original_version,approved)
            result=source_ai.match_initial(ready,approved,progress,get_key)
        except Exception:
            # Do not expose provider errors or retry a potentially billed request.
            progress('本页原题匹配未完成，已保留错题识别结果')
            result=dict(body=sha,version=original_version,failed=True)
        return set_meta(root,autoMatch=result)
    finally:
        key=None

def check_teacher_version(page,version):
    linked=page.get('teacher') or {}
    if not isinstance(version,str) or not version or linked.get('version')!=version:
        raise ValueError('原版试卷已变化，请重新打开。')
    return linked

def attach_pdf(ident,number=1,half='full',rect=None,upload=None,rotation=0,*,version=None):
    import teacher
    root=get_root(ident)
    page=read(root/'page.json')
    if not page.get('body'):
        raise ValueError('请先在本机选好试卷正文。')
    linked=page.get('teacher') or {}
    if version is not None:
        check_teacher_version(page,version)
    # Reopening an existing manual crop and saving it unchanged must not
    # create a new source version or invalidate the per-question matches.
    if (not upload and linked and not linked.get('pendingAlignment') and type(number) is int and number==linked.get('number')
            and type(rotation) is int and rotation==linked.get('rotation',0)
            and half==linked.get('half','full') and (rect is None or rect==linked.get('rect'))):
        return page
    # Save only the actual attachment and the current alignment. A broken upload
    # never replaces the last working alignment.
    with tempfile.TemporaryDirectory(dir=LIB.parent) as work:
        p=Path(work)
        source=root/'teacher.pdf'
        if upload:
            if not upload[:1024].lstrip().startswith(b'%PDF-'):
                raise ValueError('请选择 PDF 文件。')
            source=p/'teacher.pdf'
            source.write_bytes(upload)
        if not source.is_file():
            raise ValueError('请先添加原卷。')
        pdf_sha=analyze.digest(source)
        if not upload and linked.get('pdfSha',pdf_sha)!=pdf_sha:
            raise ValueError('原卷文件已变化，请重新关联原卷。')
        count=teacher.render(source,number,p/'pdf.png',half,rotation)
        result=teacher.align(root/'body.png',p/'pdf.png',p/'aligned.png',rect)
        if not upload and linked.get('pendingAlignment') and not rect and not result.get('reliable'):
            raise ValueError('自动对齐不确定，原卷已保留。请点击「手动框选」选取与批改卷相同的正文。')
        if version is not None:
            check_teacher_version(read(root/'page.json'),version)
        result.update(count=count,number=number,half=half,rotation=rotation,version=secrets.token_hex(6),
                      pdfSha=pdf_sha,alignedSha=analyze.digest(p/'aligned.png'))
        if not upload and linked.get('kind')=='images':
            result['kind']='images'
        names=['pdf.png','aligned.png']+(['teacher.pdf'] if upload else [])
        return publish(root,p,names,teacher=result)

def detach_pdf(ident):
    root=get_root(ident)
    with tempfile.TemporaryDirectory(dir=LIB.parent) as work:
        return publish(root,Path(work),[],remove=['teacher.pdf','pdf.png','aligned.png'],teacher=None)

def editor_doc(ident):
    import editor_live
    root=get_root(ident)
    page=read(root/'page.json')
    if page['stage']!='ready':
        raise ValueError('这页还没有完成识别。')
    return editor_live.build(root/'deepseek/AI实卷校对.html',root/'aligned.png' if page.get('teacher') else None)

def summary(meta):
    teacher=meta.get('teacher')
    if meta['stage']=='prepared' and teacher and not teacher.get('alignedSha'):
        # Older local PDFs/images lack a digest. Supply one with the preview
        # without migrating or otherwise changing a user's paper on disk.
        source=get_root(meta['id'])/'aligned.png'
        if source.is_file() and not source.is_symlink():
            return dict(meta,teacher=dict(teacher,alignedSha=analyze.digest(source)))
    if meta['stage']!='ready':return meta
    return page_health.ready_summary(meta,get_root(meta['id']),compact=True)

def page_version(root):
    # Atomic replacement, in-place edits and a library move all invalidate the
    # cached page. No cache is stored in the user's papers or their backups.
    versions=[]
    for name in ('page.json','aligned.png','preview.jpg','body.png','body-ocr.json',
                 'deepseek/AI实卷校对.html','deepseek/review.json',
                 'deepseek/response.json','deepseek/match-failure.json', ai_tasks.FILE):
        # Receipts only affect the actions offered for unrecognized scans.
        # A match request must not invalidate the open editor's print layers.
        if name==ai_tasks.FILE and (root/'deepseek/AI实卷校对.html').is_file():
            continue
        try:
            info=(root/name).lstat()
        except FileNotFoundError:
            versions.append(None)
            continue
        if not stat.S_ISREG(info.st_mode):
            raise ValueError('试卷文件异常。')
        versions.append((info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns,info.st_ctime_ns))
    return hashlib.sha256(repr(versions).encode()).hexdigest()


@lru_cache(maxsize=384)
def indexed_page(root,version):
    meta=page_health.metadata(root)
    if meta['stage']=='ready':
        page=page_health.ready_summary(meta,root,compact=True)
    else:
        page=summary(meta)
    if page['stage']=='prepared' and page.get('body'):
        page=dict(page)
        tasks=ai_tasks.summary(root)
        if tasks:
            page['aiTasks']=tasks
        if recognition_cache(root,page):
            page['recoverAI']=True
        elif 'recognize' in tasks:
            retry=ai_tasks.retry_id(root,'recognize',ai_tasks.identity(page['body'],page['subject']))
            if retry:
                page['retryAI']=retry
    blank=page.pop('blank',None)
    page['pageVersion']=version
    json.dumps(page,allow_nan=False)
    return page,blank


def page_layers(items):
    if not isinstance(items,list) or not 0<len(items)<=16:
        raise ValueError('请重新选择要读取的页面。')
    layers={}
    for item in items:
        root=get_root(item['id'])
        version=page_version(root)
        if item.get('pageVersion')!=version:
            raise ValueError('试卷已更新，请重新打开。')
        _,blank=indexed_page(root,version)
        if blank is None:
            raise ValueError('尚未生成校对题面。')
        layers[root.name]=blank
    return layers


def library_pages(saved,known=None,*,invalid=(),corrections=None,unfinished=None):
    """Keep every archive entry, even when one page cannot be displayed."""
    pages, issues = [], []
    known = known or {}
    owners=page_owners()
    verified=[]
    for ident in sorted(page_ids(saved,owners)):
        root = LIB/ident
        if root.is_symlink() or (root/'page.json').is_symlink() or (root/'deepseek').is_symlink():
            raise ValueError('试卷资料包含符号链接，请检查资料库。')
        meta = None
        try:
            version = page_version(root)
            unchanged = known.get(ident)==version
            if unchanged:
                meta = page_health.metadata(root)
            else:
                meta,_ = indexed_page(root,version)
            if ident in owners and (owners[ident]!=[meta['group'],meta['part']] or meta['stage']=='new'):
                issues.append(dict(id=ident,title='卷页归属异常 · '+ident[:8],repair=False))
                continue
            verified.append(meta)
            if meta['stage'] == 'new':
                if unfinished is not None and (_original_files(root) or (root/'original.png').is_file()):
                    if ident in saved:
                        raise ValueError('已保存的页面状态异常。')
                    unfinished.append({k:meta[k] for k in ('id','group','title','part','created','subject')} |
                                      dict(trashed=meta.get('scanTrash') is True))
                continue
            entry = saved.get(ident)
            if ident in invalid or (ident in saved and meta['stage']=='ready' and
                    not valid_saved_page(root,version,entry,(corrections or {}).get(ident,()))):
                issues.append(dict(id=ident,title=f"{meta['title']} · 第 {meta['part']} 页",repair=False))
                continue
            pages.append(dict(id=ident,unchanged=True,created=meta['created']) if unchanged else meta)
        except page_health.BROKEN:
            if meta is None:
                try:
                    meta = page_health.metadata(root)
                except page_health.BROKEN:
                    pass
            title = f"{meta['title']} · 第 {meta['part']} 页" if meta else '试卷页 '+ident[:8]
            repair = bool(meta and meta['stage']=='ready' and any(
                (root/'deepseek'/n).is_file() for n in ('prediction.json','response.json')))
            issues.append(dict(id=ident, title=title, repair=repair))
    remember_pages(verified)
    return sorted(pages,key=lambda p:p['created'],reverse=True), issues


@lru_cache(maxsize=16384)
def _page_limits(root,version):
    # Do not reload a full layer on an incremental refresh after LRU eviction.
    page,_=indexed_page(root,version)
    return page['height'],frozenset(q['id'] for q in page['questions'])


def valid_saved_page(root,version,entry,corrections):
    if not isinstance(entry,dict):
        return False
    height,ids=_page_limits(root,version)
    return page_health.valid_page_record(entry,height,ids,corrections)


def validate_edits(old,data):
    archive_guard.validate_update(old,data)
    # Check only edited pages, so a damaged unrelated page stays quarantined.
    changed={k for k,v in data['pages'].items() if old.get('pages',{}).get(k)!=v}
    changed.update(k.partition(':')[0] for k,v in data['corrections'].items()
                   if old.get('corrections',{}).get(k)!=v)
    corrections=archive_guard.corrections_by_page(data)
    for ident in changed:
        root=get_root(ident)
        if page_health.metadata(root)['stage']=='ready':
            if not valid_saved_page(root,page_version(root),data['pages'][ident],corrections[ident]):
                raise ValueError('选框或人工修正与题面不一致，本次更改未写入。')


def repair_page(ident, data):
    """Rebuild derivatives offline. Never change the scan, selection or notes."""
    import recognize
    import teacher_batch
    root = get_root(ident)
    meta = page_health.metadata(root)
    out = root/'deepseek'
    sha = meta.get('body')
    if meta['stage']!='ready' or not sha or analyze.digest(root/'body.png')!=sha:
        raise ValueError('正文已变化或缺失，请从独立备份核对原件。')
    try:
        page_health.ready_summary(meta,root)
    except page_health.BROKEN:
        pass
    else:
        raise ValueError('本页识别资料可正常读取，无需重建。')
    st = data.get('pages',{}).get(ident,{})
    if ident in data.get('pages',{}) and not page_health.valid_selections(st):
        raise ValueError('请从独立备份核对选框记录。')
    needed = {b['id'] for field in ('boxes','draft') for b in st.get(field) or [] if b.get('id')}
    needed.update(k.split(':',1)[1] for k in data.get('corrections',{}) if k.startswith(ident+':'))
    with tempfile.TemporaryDirectory(dir=LIB.parent) as work:
        stage = Path(work)
        for name in ('body.png','body-ocr.json'):
            shutil.copy2(root/name,stage/name)
        for name in ('prediction.json','response.json'):
            file = out/name
            if file.is_symlink() or not file.is_file():
                continue
            try:
                run = read(file)['run']
                if run.get('subject',meta['subject'] if name=='prediction.json' else None)!=meta['subject']:
                    continue
                recognize.run(stage,'',meta['subject'],cached=file)
                rebuilt = page_health.ready_summary(meta,stage)
                ids = {q['id'] for q in rebuilt['questions']}
                if needed <= ids and len(ids)==meta.get('total',len(ids)):
                    break
            except page_health.BROKEN:
                continue
        else:
            raise ValueError('未找到与正文、学科和已有选框相符的本机结果。请从备份恢复，未发起云端请求。')
        if read(root/'page.json')!=meta or analyze.digest(root/'body.png')!=sha:
            raise ValueError('重建期间试卷已改变，请重新检查。')
        trash = LIB.parent/'废纸篓'
        if trash.is_symlink():
            raise ValueError('请检查本机资料目录。')
        trash.mkdir(exist_ok=True,mode=0o700)
        prior = Path(tempfile.mkdtemp(prefix='重建前-'+ident+'-',dir=trash))
        # A fallback to the raw response also repairs a corrupt prediction.
        # Save the prior files together, and publish the replacement as one unit.
        files = page_health.RESULTS + (('prediction.json',) if file.name=='response.json' else ())
        for name in files:
            if (out/name).is_file():
                shutil.copy2(out/name,prior/name)
        teacher_batch._commit([(out,stage/'deepseek')],files)
    return dict(id=ident)


def rename(ident,title):
    title=title.strip()
    if not 0<len(title)<=60:raise ValueError('请填写试卷名，最多 60 字。')
    group=read(get_root(ident)/'page.json')['group']
    with tempfile.TemporaryDirectory(dir=LIB.parent) as work:
        changes=[]
        for p in catalog(group):
            root=get_root(p['id'])
            target=Path(work)/p['id']
            set_meta(root,destination=target,title=title)
            changes.append((root/'page.json',target))
        page_tx.commit(LIB.parent,changes)
    return dict(id=ident)
