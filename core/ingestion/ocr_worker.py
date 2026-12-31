"""Recognize one grayscale page in a short-lived, offline process."""
import json
import sys

import numpy as np
from tesserocr import PSM, PyTessBaseAPI


def recognize(pixels, models):
    # Wide margins can cause Tesseract to miss isolated Urdu lines.
    ink = pixels < 160
    rows = np.flatnonzero(ink.any(axis=1))
    if not len(rows):
        return ("", 0) if pixels.min() >= 245 else ("", -1)
    with PyTessBaseAPI(path=models, lang="eng+urd", psm=PSM.AUTO) as api:
        def read(image):
            h, w = image.shape
            api.SetImageBytes(image.tobytes(), w, h, 1, w)
            api.SetSourceResolution(200)
            return api.GetUTF8Text().strip(), api.MeanTextConf()

        text, confidence = read(pixels)
        if text:
            return text, confidence
        breaks = np.flatnonzero(np.diff(rows) > 16) + 1
        if len(breaks) >= 40:
            return "", -1
        api.SetPageSegMode(PSM.RAW_LINE)
        lines, scores = [], []
        for group in np.split(rows, breaks):
            if group[-1] - group[0] > 180:
                return "", -1
            band = slice(max(0, group[0] - 8), group[-1] + 9)
            cols = np.flatnonzero(ink[band].any(axis=0))
            line, score = read(pixels[band, max(0, cols[0] - 8):cols[-1] + 9])
            if not line:
                return "", -1
            lines.append(line)
            scores.append(score)
        return "\n".join(lines), min(scores)


if __name__ == "__main__":
    width, height = map(int, sys.argv[1:3])
    pixels = np.frombuffer(sys.stdin.buffer.read(), dtype=np.uint8).reshape(height, width)
    print(json.dumps(recognize(pixels, sys.argv[3])))
