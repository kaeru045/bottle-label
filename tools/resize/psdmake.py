#!/usr/bin/env python3
"""テンプレのPSDから、生成サイトを使わずにデザインを作る（試作 2026-12-07 ユーザー指定「テンプレは変えない」）。
PSD の「人物」フォルダより下＝背景・飾り（テンプレのまま）、「人物」＝お客様の切り抜きに入れ替え、
「人物」より上（キラキラなどのエフェクト）はそのまま重ね、「文字」フォルダは書体で描き直す（綴りは崩れない）。

  python3 psdmake.py E-256.psd photo.jpg OUTDIR --name 'Luna' --sub 'Happy Birthday' [--font allurasilver]
出力：OUTDIR/design.jpg（2880×2048）、OUTDIR/psdmake.json
"""
import argparse, json, os, sys
import cv2, numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nosite  # noqa: E402  cutout / faces / rembg

OW, OH = 2880, 2048
K = OW / 1440.0
HEAD_MIN = 290          # 頭のてっぺん（1440換算）
FRONT_C = 715


def _blend(b, s, mode):
    if mode == 'SCREEN': return 1 - (1 - b) * (1 - s)
    if mode == 'LIGHTEN': return np.maximum(b, s)
    if mode == 'DARKEN': return np.minimum(b, s)
    if mode == 'MULTIPLY': return b * s
    if mode in ('LINEAR_DODGE', 'ADD'): return np.minimum(b + s, 1)
    if mode == 'OVERLAY': return np.where(b < 0.5, 2 * b * s, 1 - 2 * (1 - b) * (1 - s))
    if mode == 'SOFT_LIGHT': return np.where(s < 0.5, b - (1 - 2 * s) * b * (1 - b), b + (2 * s - 1) * (np.sqrt(b) - b))
    if mode == 'COLOR_DODGE': return np.minimum(b / np.maximum(1 - s, 1e-3), 1)
    return s


def layer_comp(exp, roles, base=None):
    """psd_export.py の書き出しを、役割（below／above など）で選んで合成する（0〜1 の float、キャンバスの大きさ）"""
    d = json.load(open(os.path.join(exp, 'layers.json')))
    W, H = d['size']
    out = np.ones((H, W, 3), np.float32) if base is None else base.copy()
    for l in d['layers']:
        if l['role'] not in roles or not l['visible'] or not l.get('file'): continue
        im = np.array(Image.open(os.path.join(exp, l['file'])).convert('RGBA')).astype(np.float32) / 255
        x, y = l['pos']; h, w = im.shape[:2]
        x1, y1 = min(x + w, W), min(y + h, H)
        if x1 <= x or y1 <= y: continue
        im = im[:y1 - y, :x1 - x]
        a = im[:, :, 3:4] * l['opacity']
        reg = out[y:y1, x:x1]
        out[y:y1, x:x1] = reg * (1 - a) + _blend(reg, im[:, :, :3], l['blend']) * a
    return out, (W, H), d


def fix_roles(exp):
    """「人物」フォルダが無いPSD：顔が写っているレイヤーを人物にし、それより上を above にする"""
    jp = os.path.join(exp, 'layers.json'); d = json.load(open(jp))
    if any(l['role'] == 'person' for l in d['layers']): return
    best = None
    for i, l in enumerate(d['layers']):
        if l['role'] in ('text', 'skip') or not l.get('file') or not l['visible']: continue
        im = cv2.imread(os.path.join(exp, l['file']), cv2.IMREAD_UNCHANGED)
        if im is None or im.shape[2] < 4: continue
        a = im[:, :, 3:4].astype(np.float32) / 255
        rgb = (im[:, :, :3] * a + 255 * (1 - a)).astype(np.uint8)
        f = nosite.faces(rgb)
        if f and (a > 0.5).mean() < 0.6:
            sz = max(x[2] * x[3] for x in f)
            if best is None or sz > best[1]: best = (i, sz)
    if best is None: raise SystemExit('人物のレイヤーが見つかりません')
    for i, l in enumerate(d['layers']):
        if l['role'] in ('text', 'skip'): continue
        l['role'] = 'person' if i == best[0] else ('above' if i > best[0] else 'below')
    json.dump(d, open(jp, 'w'), ensure_ascii=False, indent=1)


def _top_groups(psd):
    """一番上の階層のレイヤー（下から順）と、人物・文字フォルダの位置"""
    top = list(psd)
    ip = next((i for i, l in enumerate(top) if '人物' in l.name), None)
    it = next((i for i, l in enumerate(top) if '文字' in l.name), None)
    return top, ip, it


def _comp(psd, keep):
    keep = set(id(l) for l in keep)

    def f(l):
        q = l
        while q is not None and hasattr(q, 'name'):
            if id(q) in keep: return l.is_visible()
            q = q.parent
        return False
    im = psd.composite(layer_filter=f)
    return im


def run(psd_p, photo_p, wd, name, sub, font, c1='', c2=''):
    os.makedirs(wd, exist_ok=True); info = {}
    exp = psd_p if os.path.isdir(psd_p) else os.path.join(wd, 'psd_layers')
    if not os.path.isdir(psd_p) and not os.path.exists(os.path.join(exp, 'layers.json')):
        import subprocess
        subprocess.run([sys.executable, '-I', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'psd_export.py'), psd_p, exp], check=True)
    fix_roles(exp)
    bgf, (W0, H0), d = layer_comp(exp, ('below',))
    bg = cv2.resize(cv2.cvtColor((bgf * 255).astype(np.uint8), cv2.COLOR_RGB2BGR), (OW, OH), interpolation=cv2.INTER_LANCZOS4)
    cv2.imwrite(os.path.join(wd, 'tpl_bg.jpg'), bg, [cv2.IMWRITE_JPEG_QUALITY, 92])
    # テンプレのモデル（人物レイヤー）
    pt = np.zeros((H0, W0, 4), np.float32)
    for l in d['layers']:
        if l['role'] == 'person' and l.get('file') and l['visible']:
            im = np.array(Image.open(os.path.join(exp, l['file'])).convert('RGBA')).astype(np.float32) / 255
            x, y = l['pos']; h, w = im.shape[:2]; h = min(h, H0 - y); w = min(w, W0 - x)
            a = im[:h, :w, 3:4]; pt[y:y + h, x:x + w] = pt[y:y + h, x:x + w] * (1 - a) + im[:h, :w] * a
    pt = cv2.resize(pt, (OW, OH), interpolation=cv2.INTER_AREA)
    pa_t = pt[:, :, 3]
    ys, xs = np.where(pa_t > 0.4)
    t_top = int(ys.min()); t_cx = (xs.min() + xs.max()) / 2
    tf = nosite.faces(cv2.cvtColor((pt[:, :, :3] * 255).astype(np.uint8), cv2.COLOR_RGB2BGR))
    tf = max(tf, key=lambda f: f[2] * f[3]) if tf else None
    tb = [l['bbox'] for l in d['layers'] if l['role'] == 'text' and l['visible']]
    tbox = None
    if tb:
        sx, sy = OW / W0, OH / H0
        tbox = [min(b[0] for b in tb) * sx, min(b[1] for b in tb) * sy, max(b[2] for b in tb) * sx, max(b[3] for b in tb) * sy]
    info.update(tpl_head_top_1440=round(t_top / K), tpl_face=tf, tpl_text=tbox)
    # お客様の切り抜き（顔はそのまま）
    ph = cv2.imread(photo_p); ph = ph[:int(ph.shape[0] * 0.97)]
    pa = nosite.cutout(ph)
    ys, xs = np.where(pa > 0.4)
    px0, py0, px1, py1 = xs.min(), ys.min(), xs.max(), ys.max()
    pf = nosite.faces(ph); pf = max(pf, key=lambda f: f[2] * f[3]) if pf else None
    s = (tf[3] / pf[3]) if (pf and tf) else (xs.max() - xs.min()) and ((pa_t > 0.4).any(0).sum() / (px1 - px0))
    head_top = max(t_top / K, HEAD_MIN)
    cut_bottom = (ph.shape[0] - 1 - py1) < ph.shape[0] * 0.05
    if cut_bottom and pf and tf:
        s = max(s, min((OH - head_top * K) / (py1 - py0), tf[3] * 1.35 / pf[3]))
    cx_src = (pf[0] + pf[2] / 2) if pf else (px0 + px1) / 2
    cx = FRONT_C * K
    M = np.float32([[s, 0, cx - cx_src * s], [0, s, head_top * K - py0 * s]])
    per = cv2.warpAffine(ph, M, (OW, OH), flags=cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_CONSTANT).astype(np.float32)
    al = cv2.warpAffine(pa, M, (OW, OH), flags=cv2.INTER_LINEAR)
    info.update(scale=round(float(s), 3), head_top_1440=round(head_top))
    # 明るさ・色を背景に寄せる
    ab = (al > 0.5).astype(np.uint8)
    ring = cv2.dilate(ab, np.ones((151, 151), np.uint8)) - cv2.dilate(ab, np.ones((31, 31), np.uint8))
    lb = cv2.cvtColor(bg, cv2.COLOR_BGR2LAB).astype(np.float32)
    lp = cv2.cvtColor(np.clip(per, 0, 255).astype(np.uint8), cv2.COLOR_BGR2LAB).astype(np.float32)
    shf = (lb[ring > 0].mean(0) - lp[ab > 0].mean(0)) * np.array([0.30, 0.25, 0.25]); shf[0] = np.clip(shf[0], -18, 18)
    per = cv2.cvtColor(np.clip(lp + shf, 0, 255).astype(np.uint8), cv2.COLOR_LAB2BGR).astype(np.float32)
    info['tone_shift'] = [round(float(v), 1) for v in shf]
    # 写真の端で切れている所（左右・下）はぼかしてなじませる
    edge = np.zeros_like(al)
    h0, w0 = ph.shape[:2]
    border = np.zeros((h0, w0), np.float32)
    r = max(int(min(h0, w0) * 0.04), 8)
    if (pa[:, :3] > 0.5).any(): border[:, :r] = np.linspace(0, 1, r)[None, :]
    else: border[:, :r] = 1
    if (pa[:, -3:] > 0.5).any(): border[:, -r:] = np.maximum(border[:, -r:], np.linspace(1, 0, r)[None, :]) if False else np.linspace(1, 0, r)[None, :]
    else: border[:, -r:] = 1
    border[:, r:-r] = 1
    fade = cv2.warpAffine(border, M, (OW, OH), flags=cv2.INTER_LINEAR)
    al = al * fade
    a3 = cv2.GaussianBlur(al, (0, 0), 1.3)[:, :, None]
    base = np.clip(bg.astype(np.float32) * (1 - a3) + per * a3, 0, 255).astype(np.uint8)
    # キラキラ・手前の飾りなど（人物より上のレイヤー）を描画モードどおりに重ねる
    bf = cv2.cvtColor(cv2.resize(base, (W0, H0), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB).astype(np.float32) / 255
    full, _, _ = layer_comp(exp, ('above',), base=bf)
    comp = cv2.resize(cv2.cvtColor((np.clip(full, 0, 1) * 255).astype(np.uint8), cv2.COLOR_RGB2BGR), (OW, OH), interpolation=cv2.INTER_LANCZOS4)
    # 顔は必ず元の画素（エフェクトが顔にかかっても顔の中はそのまま）
    if pf:
        fx, fy, fw, fh = pf
        fm = np.zeros((h0, w0), np.float32)
        cv2.ellipse(fm, (int(fx + fw / 2), int(fy + fh / 2)), (int(fw * 0.62), int(fh * 0.75)), 0, 0, 360, 1, -1)
        fm = cv2.warpAffine(fm, M, (OW, OH), flags=cv2.INTER_LINEAR)
        fm = cv2.GaussianBlur(fm, (0, 0), 6)[:, :, None]
        comp = np.clip(comp * (1 - fm) + base * fm, 0, 255).astype(np.uint8)
    pre = os.path.join(wd, 'pre_text.jpg'); cv2.imwrite(pre, comp, [cv2.IMWRITE_JPEG_QUALITY, 96])
    # 文字（書体で描く）：テンプレの文字の場所に、正面幅で
    import textlayer as T
    T._split2 = lambda t: None
    out = os.path.join(wd, 'design.jpg')
    if tbox:
        cyn = int(tbox[1] + (tbox[3] - tbox[1]) * 0.30)
    else:
        cyn = 1500
    cyn = max(cyn, int(head_top * K + 700)); cyn = min(cyn, 1600)
    T.apply(pre, out, name, font, cx=1440, cy=cyn, width=760, one_line=True, color1=c1, color2=c2)
    if sub: T.apply(out, out, sub, font, cx=1440, cy=min(cyn + 200, 1760), width=560, one_line=True, color1=c1, color2=c2)
    import fronttext
    info['front'] = fronttext.check(cv2.resize(cv2.imread(out), (1440, 1024)))
    json.dump(info, open(os.path.join(wd, 'psdmake.json'), 'w'), ensure_ascii=False, indent=1, default=str)
    return info


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('psd'); ap.add_argument('photo'); ap.add_argument('out')
    ap.add_argument('--name', required=True); ap.add_argument('--sub', default='Happy Birthday')
    ap.add_argument('--font', default='jgold'); ap.add_argument('--color1', default=''); ap.add_argument('--color2', default='')
    a = ap.parse_args()
    print(json.dumps(run(a.psd, a.photo, a.out, a.name, a.sub, a.font, a.color1, a.color2), ensure_ascii=False, indent=1, default=str))


if __name__ == '__main__':
    main()
