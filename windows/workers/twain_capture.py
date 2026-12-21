"""Optional, explicitly selected TWAIN backend. Never retry an uncertain WIA acquisition."""
import hashlib
import json
from math import ceil
from pathlib import Path
import sys
import tempfile


def run(args):
    import twain
    from PIL import Image
    with twain.SourceManager(ProtocolMajor=2, ProductName='Gleaner') as manager:
        names = manager.source_list
        # A TWAIN source can represent a vendor-selected port. Do not guess USB
        # or LAN or use a default source if the name is ambiguous.
        devices = {hashlib.sha256(('twain:'+n).encode()).hexdigest():n for n in names
                   if n and names.count(n)==1}
        def describe(identity):
            return dict(id=identity, name=devices[identity][:120]+' · TWAIN', transport='local')
        if args[0]=='--list':
            print(json.dumps([describe(i) for i in devices]))
            return 0
        if len(args)!=2 or args[0] not in ('--scan','--check'):
            return 64
        if args[1] not in devices:
            return 1
        check = args[0]=='--check'
        def event(value):
            if not check:
                print('scan:'+value,flush=True)
        event('found')
        with manager.open_source(devices[args[1]]) as source:
            event('open')
            current = lambda cap: source.get_capability_current(cap)[1]
            setcap = source.set_capability
            if not current(twain.CAP_UICONTROLLABLE):
                return 2
            try:
                feeder = current(twain.CAP_FEEDERENABLED)
            except (twain.exceptions.CapUnsupported,twain.exceptions.BadCapability):
                feeder = False
            if feeder:
                setcap(twain.CAP_FEEDERENABLED,twain.TWTY_BOOL,False)
                if current(twain.CAP_FEEDERENABLED):
                    return 6
            setcap(twain.CAP_XFERCOUNT,twain.TWTY_INT16,1)
            setcap(twain.ICAP_UNITS,twain.TWTY_UINT16,twain.TWUN_INCHES)
            setcap(twain.ICAP_PIXELTYPE,twain.TWTY_UINT16,twain.TWPT_RGB)
            if current(twain.ICAP_PIXELTYPE)!=twain.TWPT_RGB:
                return 7
            width,height=current(twain.ICAP_PHYSICALWIDTH),current(twain.ICAP_PHYSICALHEIGHT)
            for cap in (twain.ICAP_XRESOLUTION,twain.ICAP_YRESOLUTION):
                setcap(cap,twain.TWTY_FIX32,300.)
            dpi=round(current(twain.ICAP_XRESOLUTION))
            w,h=ceil(width*dpi),ceil(height*dpi)
            if (dpi!=round(current(twain.ICAP_YRESOLUTION)) or min(w,h)<1 or
                    max(w,h)>12000 or w*h>45000000):
                return 3
            source.set_image_layout((0.,0.,float(width),float(height)))
            config=json.dumps(dict(describe(args[1]),dpi=dpi,depth=8))
            if check:
                print(config)
                return 0
            event('settings:'+config)
            event('started')
            dest=Path('originals/scan.png')
            def receive(image,remaining):
                if dest.exists():
                    raise ValueError()
                with tempfile.TemporaryDirectory() as tmp:
                    bitmap=Path(tmp)/'scan.bmp'
                    image.save(str(bitmap))
                    with Image.open(bitmap) as src:
                        if src.mode not in ('RGB','RGBA') or max(src.size)>12000 or src.width*src.height>45000000:
                            raise ValueError()
                        src.convert('RGB').save(dest,dpi=(dpi,dpi))
                event('received')
            source.acquire_natively(receive,show_ui=False,modal=False)
            return 0 if dest.exists() else 5


if __name__=='__main__':
    try:
        sys.exit(run(sys.argv[1:]))
    except Exception as exc:
        print(type(exc).__name__,file=sys.stderr)
        sys.exit(2)
