#!/usr/bin/env python3
"""生成サイト（Decolino・HP）を使わずにテンプレからデザインを作る（試作 2026-12-07 ユーザー指定）。
テンプレは変えない（ユーザー指定）：テンプレのモデルと文字の所だけを ChatGPT で背景に戻し、ほかの画素はテンプレのまま。
人物はお客様の写真から Claude 側（rembg）で切り抜いた元の画素＝顔は変わらない。文字は ChatGPT（テンプレの文字を見本に）。

  python3 nosite.py --tpl tpl.jpg --photo photo.jpg --name 'Luna' --sub 'Happy Birthday' --out DIR
"""
import argparse, json, os, sys
import cv2, numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fronttext, openai_api  # noqa: E402

W, H = 2048, 1456                 # 1440×1024 と同じ比（k = 2048/1440）
K = W / 1440.0
HEAD_MIN = 290                    # 頭のてっぺん（1440換算）
FRONT_C = 715
_sess = {}


def rembg_mask(img, model='u2net_human_seg'):
    from rembg import remove, new_session
    if model not in _sess: _sess[model] = new_session(model)
    return np.array(remove(Image.fromarray(img[:, :, ::-1]), session=_sess[model], only_mask=True)).astype(np.float32) / 255


def cutout(ph):
    """お客様の切り抜き（isnet＋すき間埋め、ふちから背景をたどって中身を確定）"""
    b = rembg_mask(ph, 'isnet-general-use')
    r = int(max(ph.shape[:2]) * 0.035) | 1
    cl = cv2.morphologyEx((b > 0.35).astype(np.uint8), cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (r, r)))
    h, w = cl.shape; ff = cl.copy(); m2 = np.zeros((h + 2, w + 2), np.uint8)
    for x, y in [(x, 0) for x in range(0, w, 4)] + [(0, y) for y in range(0, h, 4)] + [(w - 1, y) for y in range(0, h, 4)]:
        if ff[y, x] == 0: cv2.floodFill(ff, m2, (x, y), 2)
    inner = cv2.erode((ff != 2).astype(np.uint8), np.ones((5, 5), np.uint8))
    return np.maximum(b, inner.astype(np.float32))


def faces(img):
    import check
    try: r = check.faces(img) or []
    except Exception: r = []
    return [(f[0], f[1], f[2] - f[0], f[3] - f[1]) for f in r]   # (x, y, w, h)


def gpt_patch(img, mask, box, prompt, wd, tag, refs=(), diff=False):
    """img の box を切り出し、mask の部分だけ ChatGPT で描き直して貼り戻す（refs は見本画像）"""
    x0, y0, x1, y1 = box
    crop, m = img[y0:y1, x0:x1], mask[y0:y1, x0:x1]
    h, w = crop.shape[:2]; r = w / h
    S = (1536, 1024) if r > 1.25 else (1024, 1536) if r < 0.8 else (1024, 1024)
    small = cv2.resize(np.clip(crop, 0, 255).astype(np.uint8), S, interpolation=cv2.INTER_AREA)
    ms = cv2.resize(m, S, interpolation=cv2.INTER_NEAREST)
    pi, pm, po = [os.path.join(wd, 'gpt_%s_%s.png' % (tag, n)) for n in ('in', 'mask', 'out')]
    Image.fromarray(small[:, :, ::-1]).save(pi)
    Image.fromarray(np.dstack([small[:, :, ::-1], np.where(ms > 0, 0, 255).astype(np.uint8)]), 'RGBA').save(pm)
    rp = []
    for i, r_ in enumerate(refs):                                   # 見本も同じ大きさにそろえる（マスクと大きさが違うと 400）
        im = cv2.imread(r_); f = min(S[0] / im.shape[1], S[1] / im.shape[0])
        im = cv2.resize(im, (int(im.shape[1] * f), int(im.shape[0] * f)), interpolation=cv2.INTER_AREA)
        cv = np.full((S[1], S[0], 3), 128, np.uint8); oy, ox = (S[1] - im.shape[0]) // 2, (S[0] - im.shape[1]) // 2
        cv[oy:oy + im.shape[0], ox:ox + im.shape[1]] = im
        q = os.path.join(wd, 'gpt_%s_ref%d.png' % (tag, i)); cv2.imwrite(q, cv); rp.append(q)
    openai_api.edit(prompt, po, [pi] + rp, mask=pm, size='%dx%d' % S, quality='high')
    g = cv2.resize(cv2.imread(po), (w, h), interpolation=cv2.INTER_LANCZOS4).astype(np.float32)
    soft = cv2.GaussianBlur(m.astype(np.float32), (0, 0), 4)[:, :, None]
    if diff:   # 変わった所（文字・描き足した体）だけを使う＝マスクの四角い色ムラを出さない
        d = np.abs(g - crop.astype(np.float32)).max(2)
        a = np.clip((d - 18) / 30, 0, 1)
        a = cv2.dilate(a, np.ones((5, 5), np.uint8)); a = cv2.GaussianBlur(a, (0, 0), 1.6)
        soft = soft * a[:, :, None]
    out = img.astype(np.float32).copy()
    out[y0:y1, x0:x1] = crop * (1 - soft) + g * soft
    return out


def run(tpl_p, photo_p, name, sub, wd, style='', font=''):
    os.makedirs(wd, exist_ok=True); info = {}
    tpl = cv2.resize(cv2.imread(tpl_p), (W, H), interpolation=cv2.INTER_LANCZOS4)
    # 1) テンプレのモデルと文字の場所
    tm = np.maximum(rembg_mask(tpl), rembg_mask(tpl, 'isnet-general-use') * (rembg_mask(tpl) > 0.2))
    tmb = (tm > 0.4).astype(np.uint8)
    rows = np.where(tmb.any(1))[0]
    if len(rows):                                                     # 服のすそ：下半分にある人物の列は下端まで
        y_mid = int((rows[0] + rows[-1]) / 2)
        cols = np.where(tmb[y_mid:].any(0))[0]
        for x in cols:
            ys_ = np.where(tmb[y_mid:, x])[0]
            if len(ys_): tmb[y_mid + ys_[0]:, x] = 1
    ys, xs = np.where(tmb)
    mbox = [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())] if len(xs) else None
    tf = faces(tpl); tf = max(tf, key=lambda f: f[2] * f[3]) if tf else None
    tb = fronttext.boxes(cv2.resize(tpl, (1440, 1024)))
    tb = [b for b in tb if b[1] > 400]                                    # 下の方の文字（名前・Happy Birthday）
    info.update(model_box=mbox, tpl_face=tf, tpl_text=tb)
    rm = cv2.dilate(tmb, np.ones((int(18 * K),) * 2, np.uint8))
    tbox = None
    if tb:
        tbox = [min(b[0] for b in tb) - 25, min(b[1] for b in tb) - 25, max(b[2] for b in tb) + 25, max(b[3] for b in tb) + 25]
        rm[int(tbox[1] * K):int(tbox[3] * K), int(tbox[0] * K):int(tbox[2] * K)] = 1
    # テンプレの文字の見本（あとで文字を書くときに渡す）
    ref_p = None
    if tbox:
        ref = tpl[int(tbox[1] * K):int(tbox[3] * K), int(tbox[0] * K):int(tbox[2] * K)]
        ref_p = os.path.join(wd, 'text_ref.png'); cv2.imwrite(ref_p, ref)
    # 2) モデルと文字を消して背景に戻す（マスクの外はテンプレのまま）
    bgp = os.path.join(wd, 'bg.jpg')
    bg = cv2.imread(bgp).astype(np.float32) if os.path.exists(bgp) else gpt_patch(tpl, rm, (0, 0, W, H),
        'This is a luxury champagne label background template. Edit ONLY the transparent area: completely remove the person (and anything they hold) '
        'and all lettering, and repaint that area as the same background, continuing the existing decorations, frame, flowers, light and colors naturally '
        'so it looks like the empty template. Keep every other pixel exactly unchanged. No people, no text, no new objects.', wd, 'bg')
    cv2.imwrite(os.path.join(wd, 'bg.jpg'), np.clip(bg, 0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 95])
    # 3) お客様の切り抜き（顔はそのまま）
    ph = cv2.imread(photo_p); ph = ph[:int(ph.shape[0] * 0.97)]          # スマホ画面の下のバーなどを落とす
    pa = cutout(ph)
    ys, xs = np.where(pa > 0.4)
    px0, py0, px1, py1 = xs.min(), ys.min(), xs.max(), ys.max()
    pf = faces(ph); pf = max(pf, key=lambda f: f[2] * f[3]) if pf else None
    # 大きさ：顔の高さをテンプレのモデルに合わせる（顔が取れないときは人物の幅）
    if pf and tf: s = tf[3] / pf[3]
    elif mbox: s = (mbox[2] - mbox[0]) / (px1 - px0)
    else: s = 1.0
    head_top = (mbox[1] / K) if mbox else HEAD_MIN
    head_top = max(head_top, HEAD_MIN)
    # 下まで届かないときは大きくする
    cut_bottom = (ph.shape[0] - 1 - py1) < ph.shape[0] * 0.05           # 写真の下で体が切れている
    if cut_bottom and pf and tf:                                         # 下端まで届くよう大きく（顔はテンプレの1.4倍まで）
        s = max(s, min((H - head_top * K) / (py1 - py0), tf[3] * 1.4 / pf[3]))
    s = min(s, (H - head_top * K) * 1.6 / (py1 - py0))
    cx_src = (pf[0] + pf[2] / 2) if pf else (px0 + px1) / 2
    cx = FRONT_C * K
    M = np.float32([[s, 0, cx - cx_src * s], [0, s, head_top * K - py0 * s]])
    per = cv2.warpAffine(ph, M, (W, H), flags=cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_CONSTANT).astype(np.float32)
    al = cv2.warpAffine(pa, M, (W, H), flags=cv2.INTER_LINEAR)
    info.update(scale=round(float(s), 3), head_top_1440=round(head_top), photo_face=pf)
    # 4) 人物の明るさ・色を背景に合わせる（まわりの背景へ半分寄せる）
    ab = (al > 0.5).astype(np.uint8)
    ring = cv2.dilate(ab, np.ones((151, 151), np.uint8)) - cv2.dilate(ab, np.ones((31, 31), np.uint8))
    lab_b = cv2.cvtColor(np.clip(bg, 0, 255).astype(np.uint8), cv2.COLOR_BGR2LAB).astype(np.float32)
    lab_p = cv2.cvtColor(np.clip(per, 0, 255).astype(np.uint8), cv2.COLOR_BGR2LAB).astype(np.float32)
    Pm, Bm = lab_p[ab > 0].mean(0), lab_b[ring > 0].mean(0)
    sh = (Bm - Pm) * np.array([0.30, 0.25, 0.25]); sh[0] = np.clip(sh[0], -18, 18)
    lab_p = np.clip(lab_p + sh, 0, 255)
    per = cv2.cvtColor(lab_p.astype(np.uint8), cv2.COLOR_LAB2BGR).astype(np.float32)
    info['tone_shift'] = [round(float(v), 1) for v in sh]
    a3 = cv2.GaussianBlur(al, (0, 0), 1.2)[:, :, None]
    comp = bg * (1 - a3) + per * a3
    cv2.imwrite(os.path.join(wd, 'comp.jpg'), np.clip(comp, 0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 95])
    # 5) 文字（正面、頭より下）。テンプレの文字を見本に ChatGPT で書く
    ty0 = max(int(((tbox[1] if tbox else 700)) ), 600); ty1 = min(int(tbox[3] if tbox else 900), 905)
    ty1 = max(ty1, ty0 + 150)
    tmk = np.zeros((H, W), np.uint8); tmk[int(ty0 * K):int(ty1 * K), int(470 * K):int(960 * K)] = 1
    gap = False
    pb = int(np.where((al > 0.5).any(1))[0].max())
    if cut_bottom and pb < H - 4:                                        # 体の下が足りない → 服を下へ描き足す
        xs_b = np.where(al[max(pb - 6, 0)] > 0.5)[0]
        if len(xs_b):
            gx0, gx1 = max(int(xs_b.min()) - 20, 0), min(int(xs_b.max()) + 20, W)
            tmk[pb - 8:, gx0:gx1] = 1; gap = True
            ty1 = max(ty1, int(H / K) - 100)
            al2 = al.copy(); al2[pb - 8:, gx0:gx1] = 0; al = al2
    box = (int((FRONT_C - 400) * K), int((ty0 - 200) * K), int((FRONT_C + 400) * K), min(int((ty1 + 100) * K), H))
    lines = '"%s"' % name + (' and below it, smaller, "%s"' % sub if sub else '')
    prompt = ('This is part of a luxury champagne bottle label design. Edit ONLY the transparent area; keep every other pixel unchanged. '
        + ('First, at the bottom where the clothing ends, extend the same garment fabric (fully clothed, modest, same color, texture and lighting) straight down to the bottom edge. ' if gap else '')
        + 'Write the text %s over it, spelled exactly as given%s. '
        + 'Use the same lettering style, colors, effects and mood as the lettering in the second image (the template\'s original text), but with the new words. '
        + 'The two lines must not touch or overlap. The text must be centered horizontally, stay inside the middle 50%% of this image width, and fit completely inside the transparent area with margins (never cut off). '
        + 'Keep the person, clothing and background as they are behind the letters. Do not change the face or hair. No other text, people, logos or watermarks.%s'
        ) % (lines, ' (Japanese characters exactly as written)' if any(ord(c) > 0x2E80 for c in name + sub) else '', (' Style: ' + style) if style else '')
    info['prompt'] = prompt
    if font:   # 文字は書体で描く（綴りが崩れない・日本語も正確）。ChatGPT は体の描き足しだけ
        res = comp
        if gap:
            gm = np.zeros((H, W), np.uint8); gm[pb - 8:, gx0:gx1] = 1
            gb = (max(gx0 - 300, 0), max(pb - 500, 0), min(gx1 + 300, W), H)
            res = gpt_patch(comp, gm, gb, 'This is part of a luxury champagne label design. Edit ONLY the transparent area at the bottom: extend the same garment fabric '
                '(fully clothed, modest, same color, texture and lighting) straight down to the bottom edge, blending into the background at the sides. '
                'Keep every other pixel unchanged. No text, no new objects.', wd, 'gap')
        import textlayer
        t2 = os.path.join(wd, 'pre_text.jpg'); t3 = os.path.join(wd, 'with_text.jpg')
        cv2.imwrite(t2, cv2.resize(np.clip(res, 0, 255).astype(np.uint8), (2880, 2048), interpolation=cv2.INTER_LANCZOS4), [cv2.IMWRITE_JPEG_QUALITY, 96])
        T = textlayer; T._split2 = lambda t: None                         # 名前は1行で大きく、下に小さく sub
        cyn = min(int(ty0 * 2 + 150), 1580)                                # sub の下端が下の帯（917）にかからないように
        T.apply(t2, t3, name, font, cx=1440, cy=cyn, width=760, one_line=True)
        if sub: T.apply(t3, t3, sub, font, cx=1440, cy=cyn + 190, width=520, one_line=True)
        res = cv2.resize(cv2.imread(t3), (W, H), interpolation=cv2.INTER_AREA).astype(np.float32)
        info['font'] = font
    else:
        res = gpt_patch(comp, tmk, box, prompt, wd, 'text', refs=[ref_p] if ref_p else [], diff=True)
    # 6) 頭（文字より上の人物）は必ず元の画素に戻す
    keep = (al > 0.5).astype(np.uint8); keep[int((ty0 - 4) * K):] = 0
    keep = cv2.GaussianBlur(cv2.erode(keep, np.ones((3, 3), np.uint8)).astype(np.float32), (0, 0), 1.5)[:, :, None]
    res = res * (1 - keep) + comp * keep
    out = np.clip(res, 0, 255).astype(np.uint8)
    cv2.imwrite(os.path.join(wd, 'design.jpg'), out, [cv2.IMWRITE_JPEG_QUALITY, 95])
    info['front'] = fronttext.check(cv2.resize(out, (1440, 1024)))
    json.dump(info, open(os.path.join(wd, 'nosite.json'), 'w'), ensure_ascii=False, indent=1, default=str)
    return info


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--tpl', required=True); ap.add_argument('--photo', required=True)
    ap.add_argument('--name', required=True); ap.add_argument('--sub', default='Happy Birthday')
    ap.add_argument('--style', default=''); ap.add_argument('--out', required=True)
    ap.add_argument('--font', default='', help='文字を書体で描く（textlayer の STYLES。jgold・jplatinum・vkeiblue など）。省略時は ChatGPT')
    a = ap.parse_args()
    print(json.dumps(run(a.tpl, a.photo, a.name, a.sub, a.out, a.style, a.font), ensure_ascii=False, indent=1, default=str))


if __name__ == '__main__':
    main()
