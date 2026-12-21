"""Paper: local preprocessing, scoped cloud inference and offline review."""
import argparse
import sys
from pathlib import Path
import hashlib
import re
import json
import os
import subprocess
import tempfile
from statistics import median
from PIL import Image,ImageOps
import numpy as np
import cloud, editor, ink
from prepare import body_bounds
from rebuild import retype
from layout import refine
from operators import check_operators

HERE=Path(__file__).resolve().parent
DEFAULT_PROVIDER='deepseek'

def write_json(path, obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False))
    path.chmod(0o600)

def vision(path,root):
    if sys.platform=='win32':
        helper=HERE.parent/'windows'/'workers'/'ocr.py'
        return json.loads(subprocess.check_output([sys.executable,'-I','-B','-X','utf8',str(helper),str(path)],
                          stderr=subprocess.DEVNULL, timeout=80))
    exe=root/'vision'
    source=HERE/'vision.swift'
    # A symlink comes from the host, which already picked a prebuilt or fresh binary.
    if not exe.is_file() or (not exe.is_symlink() and source.stat().st_mtime>exe.stat().st_mtime):
        subprocess.run(['swiftc',str(source),'-o',str(exe)],check=True,timeout=180)
    return json.loads(subprocess.check_output([str(exe),str(path)],timeout=80))

def prepare(path,root,already_body=False):
    with Image.open(path) as im:
        if getattr(im,'n_frames',1)!=1:raise ValueError('请一次选择一页扫描件。')
        page=ImageOps.exif_transpose(im).convert('RGB')
    # Re-encode even the approved body to drop any original EXIF/ICC metadata.
    page.info.clear()
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        file=Path(tmp)/'local.png'
        if already_body:
            box=(0,0,*page.size)
        else:
            page.save(file)
            box=body_bounds(page,vision(file,root))
        # Suppress red ink and light graphite. Keep unmodified RGB for the cloud.
        g=np.max(np.asarray(page),axis=2).astype(np.float32)
        Image.fromarray(np.uint8(np.clip(255*(g-55)/111,0,255))).save(file)
        local=vision(file,root)
    body=page.crop(box)
    body.info.clear()
    body.save(root/'body.png')
    rows=[]
    for r in local:
        if r['y']+r['h']/2<box[1] or r['x']+r['w']/2<box[0]:continue
        rows.append(dict(x=r['x']-box[0],y=r['y']-box[1],w=r['w'],h=r['h'],text=r['text']))
    write_json(root/'body-ocr.json',dict(bounds=box,rows=rows,sha256=digest(root/'body.png')))
    print('仅保存在本机。请检查正文是否已去掉个人信息：',root/'body.png')

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def validate(value,schema):
    kind=schema['type']
    if kind=='object':
        if not isinstance(value,dict):raise ValueError('识别响应结构异常')
        for key,t in schema['properties'].items():
            if key not in value:raise ValueError('识别结果缺少 '+key)
            validate(value[key],t)
    elif kind=='array':
        if not isinstance(value,list) or len(value)>250:raise ValueError('无效的题目或表格')
        for v in value:validate(v,schema['items'])
    elif kind=='integer':
        if type(value)!=int or not 0<=value<=1000:raise ValueError('题目坐标无效')
    elif kind=='string':
        if not isinstance(value,str) or len(value)>2000 or ('enum' in schema and value not in schema['enum']):
            raise ValueError('识别结果字段格式异常')

def decode(result,page,rows):
    validate(result,cloud.SCHEMA)
    W,H=page.size
    if not result['questions']:raise ValueError('没有找到题目，请检查方向和清晰度。')
    em=median([r['h'] for r in rows if W/70<r['h']<W/18] or [W/30])*.81
    regions=[]
    for raw in result['questions']:
        q={k:raw[k] for k in cloud.question['properties']}
        if not q['lines'] or not re.fullmatch(r'[0-9一二三四五六七八九十]+(?:[-.][0-9]+)*',q['id']):
            raise ValueError('题号或题干无效')
        if q['kind']=='table' and not q['tables']:raise ValueError('表格缺失')
        for t in q['tables']:
            if not t['rows'] or any(not row or len(row)!=len(t['rows'][0]) for row in t['rows']):
                raise ValueError('表格行列不一致，需人工检查')
        left,top,right,bottom=[q[k]*dim/1000 for k,dim in zip(('left','top','right','bottom'),(W,H,W,H))]
        if right-left<em or bottom-top<em*.4:raise ValueError('题框过小或坐标颠倒')
        # Snap to nearby OCR glyphs. Only use blocks whose centre is inside the model box.
        inside=[r for r in rows if left<=r['x']+r['w']/2<=right and top<=r['y']+r['h']/2<=bottom]
        for row in inside:
            x,y,w,h=(row[k] for k in ('x','y','w','h'))
            if w<right-left+em*1.5:
                left=min(left,max(x,left-em*.65));right=max(right,min(x+w,right+em*.65))
            if h<bottom-top+em:
                top=min(top,max(y,top-em*.33));bottom=max(bottom,min(y+h,bottom+em*.33))
        px,py=em*.33,em*.31
        a,b=max(0,round(left-px)),max(0,round(top-py))
        c,d=min(W,round(right+px)),min(H,round(bottom+py))
        title='第 '+q['id'].replace('-',' 题 · ') + ('' if '-' in q['id'] else ' 题')
        if raw.get('numberPending') is True:
            q['numberPending']=True
            title=f'第 {len(regions)+1} 项 · 题号待核对'
        q.update(x=a,y=b,w=c-a,h=d-b,title=title,ocrBlocks=len(inside),localCross=0)
        regions.append(q)
    refine(regions,rows,page,em)
    # Do not allow a padded crop to take a strip of its neighbour.
    for a in regions:
        for b in regions:
            if a['y']>=b['y']:continue
            overlap=min(a['x']+a['w'],b['x']+b['w'])-max(a['x'],b['x'])
            intrusion=a['y']+a['h']-b['y']
            if overlap>em and 0<=intrusion<min(a['h'],b['h'])*.5:
                shift=int(intrusion/2)+1
                a['h']-=shift;b['y']+=intrusion-shift+1;b['h']-=intrusion-shift+1
    marks=ink.detect(ink.red_mask(page))
    for m in marks:
        def distance(q):
            dx=max(q['x']-m['x'],0,m['x']-q['x']-q['w'])
            dy=max(q['y']-m['y'],0,m['y']-q['y']-q['h'])
            return (dx*dx+dy*dy)**.5
        nearest=min(regions,key=distance)
        if distance(nearest)<.68*em:
            nearest['localCross']=max(nearest['localCross'],m['support'])
            m['question']=nearest['id']
    for q in regions:
        q['lines']=list(q['lines'])
        q['operatorChecks']=check_operators(q,rows,page)
        pending=any(not item['applied'] for item in q['operatorChecks'])
        strength=q['localCross']
        if q['mark']=='wrong' and strength>=4 and not q['doubt'] and not pending:status='cross'
        elif q['mark'] in ('wrong','unclear') or strength:status='uncertain'
        else:status='none'
        q.update(status=status)
        q['svg']=retype(q,em)
    return regions,marks

def analyze(root,cached=None,provider=DEFAULT_PROVIDER):
    file=root/'body.png'
    meta=json.loads((root/'body-ocr.json').read_text())
    if digest(file)!=meta['sha256']:raise ValueError('正文已变化，请重新生成本地校对数据')
    if provider not in ('openai','deepseek'):raise ValueError('不支持的模型服务')
    if cached:
        result=json.loads(Path(cached).read_text())
        if result['run']['provider']!=provider:raise ValueError('缓存与当前模型不匹配，请指定正确的 --provider')
    elif provider=='deepseek':
        import deepseek
        import time
        usage_file=root/f'deepseek-usage-{time.time_ns()}.json'
        result=deepseek.predict(file,on_usage=lambda run:write_json(usage_file,run))
    else:
        result=cloud.predict(file)
    if result['run']['sha256']!=digest(file):raise ValueError('推理结果与当前正文不一致')
    validate(result,cloud.SCHEMA)
    out=root/provider
    out.mkdir(exist_ok=True,mode=0o700)
    write_json(out/'prediction.json',result)
    page=Image.open(file).convert('RGB')
    items,hits=decode(result,page,meta['rows'])
    report=dict(run=result['run'],bounds=meta['bounds'],intersections=hits,
                questions=[{k:v for k,v in q.items() if k!='svg'} for q in items])
    write_json(out/'review.json',report)
    html=editor.build(page,items,out/'AI实卷校对.html',result['run'].get('model') or result['run']['requested'])
    print(result['run']['provider'],result['run']['model'],len(items),'个题目区域')
    for q in items:
        print(q['id'],q['mark'],q['localCross'],q['status'],*[q[k] for k in ('x','y','w','h')])
    print(html)
    return html

if __name__=='__main__':
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['prepare','recognize','replay'])
    parser.add_argument('folder',type=Path)
    parser.add_argument('--input',type=Path)
    parser.add_argument('--body',action='store_true',help='输入已手工去除个人信息的纯正文')
    parser.add_argument('--provider',choices=['openai','deepseek'],default=DEFAULT_PROVIDER)
    parser.add_argument('--cached',type=Path)
    opts=parser.parse_args()
    opts.folder.mkdir(exist_ok=True,parents=True,mode=0o700)
    if opts.action=='prepare':
        if not opts.input:parser.error('需要 --input')
        prepare(opts.input,opts.folder,opts.body)
    elif opts.action=='recognize':
        analyze(opts.folder,provider=opts.provider)
    else:
        analyze(opts.folder,opts.cached or opts.folder/opts.provider/'prediction.json',opts.provider)
