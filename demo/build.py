"""Bundle the reviewed worksheet, editor and demo as one offline page."""
import json
import os
from pathlib import Path
import re
import bridge

BASE = Path(__file__).resolve().parent
OUT = BASE.parent / "拾题-Demo.html"


def read(name):
    return (BASE / name).read_text(encoding='utf-8')


def pack(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(',', ':')).replace('<', r'\u003c')


def build():
    # The saved demo editor predates the shared window / editor scrollbars.
    editor = re.sub(r'scrollbar-width:thin;scrollbar-color:#[\da-f]+ transparent', '', bridge.build())
    editor = editor.replace('</style>', read('scrollbars.css') + '</style>')
    editor = editor.replace('</script>', read('scrollbars.js') + '</script>')
    geometry = json.loads(re.search(r'const questions=(\[.*?\]);', editor, re.S)[1])
    assert len(geometry) == 12
    assert '苗苗在本班' in editor
    html = (read('shell.html')
            .replace('@STYLE@', read('design.css') + '\n' + read('scrollbars.css') + '\n' + read('print.css'))
            .replace('@ART@', read('hero.svg'))
            .replace('@DATA@', 'const EDITOR=' + pack(editor) + ', QUESTIONS=' + pack(geometry) + ';')
            .replace('@CODE@', '\n;\n'.join(read(name) for name in ('scrollbars.js', 'print.js', 'picker.js', 'app.js'))))
    os.umask(0o077)
    OUT.write_text(html, encoding='utf-8')
    OUT.chmod(0o600)
    print(OUT, OUT.stat().st_size)


if __name__ == '__main__':
    build()
