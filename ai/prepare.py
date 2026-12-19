import re
from statistics import median
def body_bounds(im,ocr):
    """Search for first exercise heading or aligned numbered rows, excluding the binding strip."""
    rows=[r for r in ocr if re.match(r'^\s*\d{1,2}[.．、]',r['text'])]
    if len(rows)<2:
        raise ValueError("未定位到题号列。请先手工裁掉个人信息，再用 --body 输入仅含正文的图片。")
    x=median(r['x'] for r in rows)
    rows=sorted((r for r in rows if abs(r['x']-x)<im.width*.035),key=lambda r:r['y'])
    if len(rows)<2:raise ValueError("题号列不确定，需手工裁切。")
    h=median(r['h'] for r in rows)
    first=rows[0]
    above=[r for r in ocr if abs(r['x']-x)<h and 0<first['y']-r['y']<2.3*h and re.search('填空|读题|计算|选择|判断|写出',r['text'])]
    top=min([first['y']]+[r['y'] for r in above])
    bounds=(max(0,int(x-.45*h)),max(0,int(top-.24*h)),im.width,im.height)
    import numpy as np
    area=np.asarray(im.crop(bounds).convert('L'))
    ys=np.flatnonzero((area<150).sum(1)>area.shape[1]*.008)
    bottom=min(im.height,bounds[1]+int(ys.max()+h*.65))
    return (*bounds[:3],bottom)
