"""Render typed question structures only. Model output is data, never executable markup."""
from html import escape
import re
import unicodedata

def length(s):
    return sum(1 if unicodedata.east_asian_width(c) in 'WF' else .55 for c in s)

def text(x,y,content,size,maxwidth,center=False):
    content=content.strip().replace('－','−')
    width=min(maxwidth,length(content)*size)
    if not content or width<=0:return ''
    anchor='middle' if center else 'start'
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size:.1f}" text-anchor="{anchor}" '
            f'textLength="{width:.1f}" lengthAdjust="spacingAndGlyphs" xml:space="preserve">{escape(content)}</text>')

def retype(q,em):
    w,h=q['w'],q['h']
    parts=['<g font-family="Songti SC, STSong, SimSun, serif" fill="#171921">']
    lines=q['lines']
    if q['kind']=='comparison' and len(lines)==1 and re.search('[○〇◯]',lines[0]):
        a,b=re.split('[○〇◯]',lines[0],1)
        fs=min(1.14*em,h*.48,w/(length(a+b)+3.6))
        r=.97*fs
        left=(w-(length(a+b)+2.7)*fs)/2
        cx=left+(length(a)+1.35)*fs
        parts.extend([text(left,h/2+.32*fs,a,fs,w),
                      f'<circle cx="{cx}" cy="{h/2}" r="{r}" stroke="#222" stroke-width="{fs*.045}" fill="none"/>',
                      text(cx+r+.38*fs,h/2+.32*fs,b,fs,w)])
    else:
        tables=q['tables']
        n=len(lines)
        rows=max((len(t['rows']) for t in tables),default=0)
        step=h/(n+1.2*rows)
        size=min(em,step*.69)
        for i,line in enumerate(lines):
            left=em*.34
            if not i and not q.get('numberPending'):
                num=q['id']+'．'
                parts.append('<g class="origNum">'+text(left,step*.5+.34*size,num,size,1.9*em)+'</g>')
            left+=1.96*em
            parts.append(text(left,step*(i+.5)+.34*size,line,size,w-left-.35*em))
        for i,table in enumerate(tables):
            slot=w/len(tables)
            label=table['label'].rstrip('：:')
            name_width=min(slot*.32,em*(length(label)+1.25)) if label else 0
            x=slot*i+name_width+.46*em
            tw=slot-name_width-1.05*em
            cols=max(len(row) for row in table['rows'])
            cw=tw/cols
            y=step*n+.10*em
            th=h-y-.36*em
            rh=th/len(table['rows'])
            fs=min(size,rh*.58,cw*.24)
            if label:parts.append(text(x-name_width,y+th/2+fs*.35,label+'：',fs,name_width))
            parts.append(f'<rect x="{x}" y="{y}" width="{tw}" height="{th}" fill="none" stroke="#282828" stroke-width="3"/>')
            for col in range(1,cols):
                parts.append(f'<path d="M{x+col*cw} {y}v{th}" fill="none" stroke="#333" stroke-width="2.4"/>')
            for j,row in enumerate(table['rows']):
                if j:parts.append(f'<path d="M{x} {y+j*rh}h{tw}" stroke="#333" stroke-width="2.4"/>')
                for k,val in enumerate(row):
                    parts.append(text(x+cw*(k+.5),y+rh*(j+.5)+fs*.34,val,fs,cw-.35*em,True))
    return ''.join(parts)+'</g>'
