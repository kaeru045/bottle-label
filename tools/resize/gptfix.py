#!/usr/bin/env python3
"""登録前の仕上げ（試作 2026-12-06 ユーザー指定）：頭の位置を確かめて直し、文字を ChatGPT で書き直す。
- 人物（顔）は Claude 側（rembg）で切り抜いた元の画素をそのまま使う＝顔は変わらない。
- 背景の描き足し（頭を下げたときの上の余白）と文字は ChatGPT（openai_api.edit、マスクの部分だけ使う）。
- 頭のてっぺんは 1440×1024 換算で 270px 以上下（目標 HEAD_TOP）。文字は正面（506〜923px）に収める。

  python3 gptfix.py design.jpg out.jpg --text 'Nazuna' --sub 'Happy Birthday' [--style '…'] [--dir DIR]
"""
import argparse, json, os, sys
import cv2, numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fronttext, openai_api  # noqa: E402

HEAD_MIN, HEAD_TOP = 270, 290
NOSHIFT = False  # --no-shift で頭の位置は直さない（文字だけ）
AREA = None   # --area x0,y0,x1,y1（1440換算）で文字の場所を指定
FRONT = (520, 910)
TOP_BAND, BOTTOM_BAND = 254, 917


def person_mask(img):
    from rembg import remove, new_session
    sess = new_session('u2net_human_seg')
    a = np.array(remove(Image.fromarray(img[:, :, ::-1]), session=sess, only_mask=True))
    return (a > 128).astype(np.uint8)


def head_top(m, W):
    """人物マスクの中央付近でいちばん上の行（その画像の px）"""
    x0, x1 = int(W * 0.30), int(W * 0.70)
    rows = np.where(m[:, x0:x1].sum(1) > W * 0.012)[0]
    return int(rows[0]) if len(rows) else None


def gpt_patch(img, mask, box, size, prompt, wd, tag, k):
    """img の box を切り出し、mask の部分だけ ChatGPT で描き直して貼り戻す"""
    x0, y0, x1, y1 = box
    crop, m = img[y0:y1, x0:x1], mask[y0:y1, x0:x1]
    h, w = crop.shape[:2]
    if size is None:
        r = w / h
        size = (1536, 1024) if r > 1.25 else (1024, 1536) if r < 0.8 else (1024, 1024)
    S = size
    small = cv2.resize(np.clip(crop, 0, 255).astype(np.uint8), S, interpolation=cv2.INTER_AREA)
    ms = cv2.resize(m, S, interpolation=cv2.INTER_NEAREST)
    pi, pm, po = [os.path.join(wd, 'gpt_%s_%s.png' % (tag, n)) for n in ('in', 'mask', 'out')]
    Image.fromarray(small[:, :, ::-1]).save(pi)
    Image.fromarray(np.dstack([small[:, :, ::-1], np.where(ms > 0, 0, 255).astype(np.uint8)]), 'RGBA').save(pm)
    openai_api.edit(prompt, po, [pi], mask=pm, size='%dx%d' % S, quality='high')
    g = cv2.resize(cv2.imread(po), (w, h), interpolation=cv2.INTER_LANCZOS4).astype(np.float32)
    soft = cv2.GaussianBlur(m.astype(np.float32), (0, 0), 3 * k)[:, :, None]
    out = img.astype(np.float32).copy()
    out[y0:y1, x0:x1] = crop * (1 - soft) + g * soft
    return out


def run(src, out, text, sub, style, wd):
    os.makedirs(wd, exist_ok=True)
    img = cv2.imread(src)
    H, W = img.shape[:2]
    k = W / 1440.0                       # 1440換算 → この画像の px
    pm = person_mask(img)
    ht = head_top(pm, W)
    info = {'head_top_1440': round(ht / k) if ht is not None else None}
    # 1) 頭が上の帯に近い → 全体を下げる（上にできた余白は ChatGPT で背景を描き足す）
    d = 0
    if ht is not None and ht / k < HEAD_MIN and not NOSHIFT:
        d = int(round((HEAD_TOP - ht / k) * k))
    sh = np.zeros_like(img); sh[d:] = img[:H - d]
    pm2 = np.zeros_like(pm); pm2[d:] = pm[:H - d]
    info['shift_1440'] = round(d / k)
    # 2) 今の文字の場所（PP-OCR の文字検出、1440換算）
    bs = fronttext.boxes(cv2.resize(sh, (1440, 1024)))
    bs = [b for b in bs if b[1] > (ht / k if ht is not None else 0) + 60 and b[3] < 1010 and (b[3] - b[1]) < 160]   # 頭より下の文字（名前など）
    if bs:   # いちばん幅の広い文字（名前）と、そのすぐ上下の行だけ（体や手を文字と間違えて広く描き直さない）
        mb = max(bs, key=lambda b: b[2] - b[0])
        bs = [b for b in bs if b is mb or (b[1] < mb[3] + 60 and b[3] > mb[1] - 60 and min(b[2], mb[2]) - max(b[0], mb[0]) > 0.3 * (b[2] - b[0]) and (b[2] - b[0]) > 2 * (b[3] - b[1]))]
    if AREA: bs = [AREA]
    info['text_boxes'] = bs
    mask = np.zeros((H, W), np.uint8)
    if d: mask[:d + int(6 * k)] = 1
    if bs:
        x0 = min(b[0] for b in bs); y0 = min(b[1] for b in bs); x1 = max(b[2] for b in bs); y1 = max(b[3] for b in bs)
        x0, x1 = x0 - 30, x1 + 30
        y0, y1 = max(y0 - 30, TOP_BAND), min(y1 + 40, BOTTOM_BAND)
        mask[int(y0 * k):int(y1 * k), int(x0 * k):int(x1 * k)] = 1
        info['text_area'] = [x0, y0, x1, y1]
    # 3) ChatGPT：マスクの部分だけ描き直す。上の余白は全体で、文字は正面まわりを切り出して（文字を正面に収めやすくする）
    res = sh.copy()
    if d:
        top = np.zeros((H, W), np.uint8); top[:d + int(6 * k)] = 1
        res = gpt_patch(res, top, (0, 0, W, H), (1536, 1024),
            'This is a luxury champagne bottle label design. Edit ONLY the transparent area at the very top: extend the existing background '
            'naturally (same curtains, light, colors and decorations). No people, no text. Keep every other pixel unchanged.', wd, 'top', k)
    ta = info.get('text_area')
    if ta:
        cx = (FRONT[0] + FRONT[1]) / 2
        bx0, bx1 = int((cx - 400) * k), int((cx + 400) * k)          # 幅800（1440換算）、文字は真ん中半分＝正面
        by0 = int(max(ta[1] - 200, 0) * k); by1 = min(int((ta[3] + 100) * k), H)
        tm = np.zeros((H, W), np.uint8); tm[int(ta[1] * k):int(ta[3] * k), int(ta[0] * k):int(ta[2] * k)] = 1
        lines = '"%s"' % text + (' and below it, smaller, "%s"' % sub if sub else '')
        prompt = ('This is part of a luxury champagne bottle label design. Edit ONLY the transparent area; keep every other pixel unchanged. '
            'Completely remove the old lettering there and repaint the clothing/body and background underneath it naturally, then write the text %s '
            'in one new, elegant, high-end typeface that matches the design colors (beautiful metallic, glowing 3D lettering), spelled exactly as given. '
            'The text must be centered horizontally and stay inside the middle 50%% of this image width, with clear margins on the left and right. %s'
            'Do not change the face, hair or pose. Do not add any other text, people, logos or watermarks.') % (lines, ('Style: %s. ' % style) if style else '')
        info['prompt'] = prompt
        res = gpt_patch(res, tm, (bx0, by0, bx1, by1), None, prompt, wd, 'text', k)
    # 4) 頭（文字より上の人物）は必ず元の画素に戻す（顔は変えない）
    keep = pm2.copy()
    if ta: keep[int((ta[1] - 4) * k):] = 0
    keep = cv2.GaussianBlur(cv2.erode(keep, np.ones((3, 3), np.uint8)).astype(np.float32), (0, 0), 1.5)[:, :, None]
    res = np.clip(res * (1 - keep) + sh * keep, 0, 255).astype(np.uint8)
    cv2.imwrite(out, res, [cv2.IMWRITE_JPEG_QUALITY, 95])
    # 5) 確かめ：頭の位置・文字が正面に収まっているか
    ht2 = head_top(person_mask(res), W)
    info['after_head_top_1440'] = round(ht2 / k) if ht2 is not None else None
    info['after_front'] = fronttext.check(cv2.resize(res, (1440, 1024)))
    json.dump(info, open(os.path.join(wd, 'gptfix.json'), 'w'), ensure_ascii=False, indent=1)
    return info


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('design'); ap.add_argument('out')
    ap.add_argument('--text', required=True); ap.add_argument('--sub', default='')
    ap.add_argument('--style', default=''); ap.add_argument('--dir'); ap.add_argument('--area', default=''); ap.add_argument('--no-shift', action='store_true')
    a = ap.parse_args()
    global AREA, NOSHIFT
    NOSHIFT = a.no_shift
    if a.area: AREA = [int(v) for v in a.area.split(',')]
    print(json.dumps(run(a.design, a.out, a.text, a.sub, a.style, a.dir or os.path.dirname(os.path.abspath(a.out))), ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
