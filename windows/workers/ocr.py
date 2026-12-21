"""Offline PP-OCR. Emit Apple Vision compatible text rows in input pixel coordinates."""
import contextlib
import json
import math
import sys

from PIL import Image


def rows(result, width, height):
    for polygon, text, probability in result or []:
        xs, ys = zip(*polygon)
        left, top = max(0, math.floor(min(xs))), max(0, math.floor(min(ys)))
        right, bottom = min(width,math.ceil(max(xs))), min(height,math.ceil(max(ys)))
        if right > left and bottom > top and text:
            yield dict(x=left, y=top, w=right-left, h=bottom-top, text=text,
                       confidence=float(probability), chars=[])


def recognize(path):
    from rapidocr_onnxruntime import RapidOCR
    import numpy as np
    with Image.open(path) as image:
        pixels = np.array(image.convert('RGB'))[:,:,::-1].copy()
        result, _ = RapidOCR(intra_op_num_threads=3, inter_op_num_threads=1)(pixels)
        return list(rows(result, image.width, image.height))


if __name__ == '__main__':
    with contextlib.redirect_stdout(sys.stderr):
        data = recognize(sys.argv[1])
    print(json.dumps(data, allow_nan=False))
