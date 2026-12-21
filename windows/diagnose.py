"""Run the packaged acquisition command, never start the account service or use a real library."""
import json
import os
from pathlib import Path
import sys
import tempfile
from PIL import Image

bin_dir,backend,op,*ids = sys.argv[1:]
sys.path.insert(0,str(Path(bin_dir)/'Paper/shiti'))
os.environ.pop('SHITI_MOCK_SCANNER',None)
os.environ.pop('SHITI_REQUIRE_HOME',None)
os.environ['SHITI_SCANNER_BACKEND']=backend
with tempfile.TemporaryDirectory(prefix='gleaner-scanner-') as work:
    os.environ['SHITI_HOME']=work
    import engine
    if op=='--list':
        print(json.dumps(engine.scanner_query(),indent=2,ensure_ascii=False))
    elif op=='--check':
        print(json.dumps(engine.scanner_query(ids[0]),indent=2,ensure_ascii=False))
    elif op=='--scan':
        folder=Path(bin_dir).parent/'scanner-test'
        folder.mkdir(exist_ok=True)
        root=Path(tempfile.mkdtemp(dir=folder))
        (root/'originals').mkdir()
        print('Output:',root)
        def progress(event):
            print(event.stage,event,event.percent or '',flush=True)
        settings=engine._capture(root,progress,ids[0])
        files=engine._original_files(root)
        if len(files)!=1:
            raise ValueError('Expected one file')
        engine.read_input(files[0])
        with Image.open(files[0]) as src:
            print(json.dumps(dict(settings,mode=src.mode,size=src.size,format=src.format),ensure_ascii=False))
            if src.mode not in ('RGB','RGBA'):
                raise ValueError('Not RGB color')
    else:
        sys.exit(64)
