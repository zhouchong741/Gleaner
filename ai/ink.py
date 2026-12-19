"""Local multi-radius red-stroke check, in 300 dpi coordinates."""
import numpy as np
from PIL import Image,ImageFilter

def red_mask(image):
    # Relative colour thresholds reject gray pencils and near-white scanner noise.
    # Work on strips to avoid allocating several full-page int16 intermediates.
    mask = np.zeros((image.height, image.width), dtype=bool)
    for y in range(0, image.height, 256):
        stop = min(image.height, y + 256)
        pixels = np.asarray(image.crop((0, y, image.width, stop)), dtype=np.int16)
        r, g, b = pixels.transpose(2, 0, 1)
        mask[y:stop] = (r > 60) & (r - g >= 23) & (r - b >= 11) & ((r - g) * 9 >= r)
    return mask


def components(mask, step):
    # Join nearby pen segments on a small occupancy grid. Traverse only inked cells.
    h, w = mask.shape
    grid = np.pad(mask, ((0, -h % step), (0, -w % step)))
    grid = grid.reshape(grid.shape[0] // step, step, -1, step).any(axis=(1, 3))
    grid = np.pad(np.asarray(Image.fromarray(grid.astype('uint8')).filter(
        ImageFilter.MaxFilter(3))), 1)
    for row, col in zip(*grid.nonzero()):
        if not grid[row, col]:
            continue
        todo = [(int(row), int(col))]
        grid[row, col] = 0
        cells = []
        while todo:
            j, i = todo.pop()
            cells.append((i, j))
            for a in range(j - 1, j + 2):
                for b in range(i - 1, i + 2):
                    if grid[a, b]:
                        grid[a, b] = 0
                        todo.append((a, b))
        cols, rows = zip(*cells)
        x, y = (min(cols) - 1) * step, (min(rows) - 1) * step
        ys, xs = mask[y:max(rows)*step, x:max(cols)*step].nonzero()
        if xs.size:
            yield xs + x, ys + y


def detect(mask):
    hits=[]
    # Around a true intersection, a small ring cuts four distinct strokes.
    angles=np.arange(96)*np.pi/48
    for xx,yy in components(mask,2):
        if xx.size<160 or min(np.ptp(xx),np.ptp(yy))<30:continue
        x0,y0=int(xx.min()),int(yy.min())
        roi=np.zeros((int(np.ptp(yy))+101,int(np.ptp(xx))+101),np.uint8)
        roi[yy-y0+50,xx-x0+50]=1
        dense=np.asarray(Image.fromarray(roi).filter(ImageFilter.MaxFilter(5)))
        X,Y=xx[::3]-x0+50,yy[::3]-y0+50
        votes=np.zeros_like(X)
        for radius in (13,18,23,29,36,43):
            i=X[:,None]+np.rint(radius*np.cos(angles)).astype(int)
            j=Y[:,None]+np.rint(radius*np.sin(angles)).astype(int)
            ring=dense[j,i]>0
            entry=ring & ~np.roll(ring,1,axis=1)
            count=entry.sum(1)
            for idx in np.flatnonzero(count==4):
                rays=np.flatnonzero(entry[idx])
                gaps=np.diff(np.append(rays,rays[0]+96))
                if gaps.min()>=7 and gaps.max()<=42 and np.max(abs(rays[2:]-rays[:2]-48))<=14:
                    votes[idx]+=1
        if votes.max()>=2:
            candidates=votes==votes.max()
            x=int(np.median(X[candidates]))+x0-50;y=int(np.median(Y[candidates]))+y0-50
            hits.append(dict(x=x,y=y,support=int(votes.max()),bbox=[x0,y0,int(np.ptp(xx)),int(np.ptp(yy))]))
    return sorted(hits,key=lambda m:m['y'])
