#!/usr/bin/env python3
"""書体で入れた文字を、ChatGPT（OpenAI 画像）で豪華な文字に描き直す（2026-12-07 ユーザー指定「チャッピーの方が文字いい」「自動のリサイズには組み込む」）。

流れ：
1. textlayer で書体の文字を入れた画像（場所・大きさ・綴りの見本）と、その文字の箱（text_box）を受け取る
2. 文字の箱のまわり（余白つき）だけを透明にして ChatGPT に描き直させる。顔の範囲はマスクから外す
3. 描き直した文字を ChatGPT（文字を読むモデル）に読ませ、依頼の文字と一字も違わないか確かめる
4. 顔のチェック（check.faces で書体版と比べる）・正面に収まっているか（fronttext）を確かめる
どれかがだめなら書体の文字のまま（fallback）。

  python3 gpttext.py with_text.jpg out.jpg --text 'Rara' --box x0,y0,x1,y1 [--style '…']
"""
import argparse, base64, json, os, re, sys, unicodedata
import cv2, numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import openai_api  # noqa: E402

W, H = 2880, 2048


def _norm(s):
    s = unicodedata.normalize('NFKC', s or '')
    return re.sub(r'[\s|・･]+', '', s)


def read_text(img_path):
    """ChatGPT に画像の文字をそのまま書き出させる"""
    b = base64.b64encode(open(img_path, 'rb').read()).decode()
    body = {'model': os.environ.get('OPENAI_VISION_MODEL', 'gpt-5-mini'),
            'input': [{'role': 'user', 'content': [
                {'type': 'input_text', 'text': 'Transcribe exactly the decorative lettering in this image, character by character, keeping case, '
                 'Japanese characters and punctuation as drawn. A kanji whose parts sit side by side (e.g. a radical on the left) is ONE character: write it as that single kanji. If a character is malformed, broken, cut off or not a real character, write ? for it. '
                 'Reply with only the text, one line per line of lettering.'},
                {'type': 'input_image', 'image_url': 'data:image/jpeg;base64,' + b}]}]}
    r = openai_api.call('/v1/responses', body)
    return r.get('output_text') or ''.join(c.get('text', '') for o in r.get('output', []) for c in (o.get('content') or []))


def faces(img):
    import check
    try: return check.faces(img) or []
    except Exception: return []


def restyle(src, out, text, box, style='', wd=None, base=None):
    """src＝書体の文字入り（2880×2048）、box＝文字の箱（2880×2048 の座標）。結果 dict（ok と理由）"""
    wd = wd or os.path.dirname(os.path.abspath(out)); os.makedirs(wd, exist_ok=True)
    im = cv2.imread(src); assert im.shape[1] == W
    x0, y0, x1, y1 = box; bw, bh = x1 - x0, y1 - y0
    px, py = int(bw * 0.10 + 24), int(bh * 0.30 + 24)
    mx0, my0, mx1, my1 = max(0, x0 - px), max(0, y0 - py), min(W, x1 + px), min(H, y1 + py)
    mask = np.zeros((H, W), np.uint8); mask[my0:my1, mx0:mx1] = 1
    letters = None
    if base:  # 文字の形に沿ったマスク（四角いプレートを描かせない）：書体の文字＝文字なしの下地との違い
        b0 = cv2.imread(base)
        if b0 is not None and b0.shape == im.shape:
            d = (np.abs(im.astype(np.int16) - b0.astype(np.int16)).max(2) > 24).astype(np.uint8) * mask
            if d.sum() > 500:
                letters = d
                # 横は広めに（ChatGPT の文字は書体より少し幅が出るので、端の文字が切れないように）
                mask = cv2.dilate(d, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (int(bw * 0.16 + bh * 0.18) | 1, int(bh * 0.22) | 1)))
    # 人物（体・腕・手）は文字のすぐまわり以外は描き直させない（2026-12-07 ダイヤモンド玲で腕・ブレスレットが消された件）
    if letters is not None:
        try:
            import gptfix
            pm = gptfix.person_mask(b0)
            keep = cv2.dilate(letters, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (int(bh * 0.06) | 1, int(bh * 0.06) | 1)))
            mask = (mask * (1 - pm * (1 - keep))).astype(np.uint8)
        except Exception as e:
            print('person mask:', e, file=sys.stderr)
    fs = faces(im)
    for f in fs:  # 顔はマスクから外す（顔は描き直させない）
        fx0, fy0, fx1, fy1 = [int(v) for v in f[:4]]
        mask[max(0, fy0 - 20):fy1 + 20, max(0, fx0 - 20):fx1 + 20] = 0
    # 切り出し（文字の箱を中心に、まわりの様子も見せる）
    cx, cy = (mx0 + mx1) // 2, (my0 + my1) // 2
    cw = max(mx1 - mx0 + 600, 1200); ch = int(cw / 1.5)
    bx0 = int(np.clip(cx - cw // 2, 0, W - cw)); by0 = int(np.clip(cy - ch // 2, 0, max(0, H - ch)))
    bx1, by1 = min(W, bx0 + cw), min(H, by0 + ch)
    crop, m = im[by0:by1, bx0:bx1], mask[by0:by1, bx0:bx1]
    S = (1536, 1024)
    small = cv2.resize(crop, S, interpolation=cv2.INTER_AREA)
    ms = cv2.resize(m, S, interpolation=cv2.INTER_NEAREST)
    pi, pm, po = [os.path.join(wd, 'gpttext_%s.png' % n) for n in ('in', 'mask', 'out')]
    Image.fromarray(small[:, :, ::-1]).save(pi)
    Image.fromarray(np.dstack([small[:, :, ::-1], np.where(ms > 0, 0, 255).astype(np.uint8)]), 'RGBA').save(pm)
    lines = [t for t in text.split('|') if t.strip()]
    prompt = ('This is part of a luxury champagne bottle label. Edit ONLY the transparent area. Inside it there is lettering that reads: '
              + ' / '.join('"%s"' % t for t in lines) +
              '. Repaint that same lettering as beautiful, high-end, metallic 3D lettering with depth, highlights and a soft glow that suits the design. '
              'Keep EXACTLY the same characters, spelling, letter case, line breaks, position and overall size (the same width as the existing lettering, never wider); every character, including the first and last letter of each line, must be correct, complete and fully inside the transparent area. '
              'Directly on the existing picture: no plaque, panel, box, banner or dark background behind the letters; the photo must stay visible around and between the letters. Do not add any other text, people, logos, icons or objects, and do not change anything outside the transparent area.'
              + (' Style: %s.' % style if style else '')
              + (' Character check: ' + ', '.join('%s = U+%04X' % (c, ord(c)) for c in dict.fromkeys(text) if ord(c) > 0x2FFF)
                 + '. Draw each of these exact characters with every stroke correct (copy the stroke structure of the existing lettering); do not simplify or substitute similar characters.' if any(ord(c) > 0x2FFF for c in text) else ''))
    openai_api.edit(prompt, po, [pi], mask=pm, size='1536x1024', quality='high')
    g = cv2.resize(cv2.imread(po), (bx1 - bx0, by1 - by0), interpolation=cv2.INTER_LANCZOS4).astype(np.float32)
    soft = cv2.GaussianBlur(m.astype(np.float32), (0, 0), 4)[:, :, None]
    res = im.astype(np.float32).copy()
    res[by0:by1, bx0:bx1] = crop * (1 - soft) + g * soft
    res = np.clip(res, 0, 255).astype(np.uint8)
    if base and letters is not None:
        # 変わった所は元に戻す（2026-12-07 ユーザー指定「変わったところは修正しろ」）：ChatGPT の文字の画素だけを使い、ほかは文字なしの下地のまま
        dd = (np.abs(res.astype(np.int16) - b0.astype(np.int16)).max(2) > 40).astype(np.uint8) * (mask > 0)
        dd = cv2.morphologyEx(dd, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        dd = cv2.morphologyEx(dd, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))
        n, lab, st, _ = cv2.connectedComponentsWithStats(dd)
        near = cv2.dilate(letters, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (int(bh * 0.25) | 1, int(bh * 0.25) | 1)))
        keepm = np.zeros_like(dd)
        for i in range(1, n):
            comp = lab == i
            if st[i, 4] > 80 and (near[comp] > 0).mean() > 0.5: keepm[comp] = 1
        # 文字の内側の穴（暗いすき間）も文字として残す
        cs, _ = cv2.findContours(keepm, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        fill = np.zeros_like(keepm); cv2.drawContours(fill, cs, -1, 1, -1)
        lm = cv2.GaussianBlur(cv2.dilate(fill, np.ones((5, 5), np.uint8)).astype(np.float32), (0, 0), 2)[:, :, None]
        res = np.clip(b0.astype(np.float32) * (1 - lm) + res.astype(np.float32) * lm, 0, 255).astype(np.uint8)
    cand = os.path.join(wd, 'gpttext_candidate.jpg'); cv2.imwrite(cand, res, [cv2.IMWRITE_JPEG_QUALITY, 95])
    info = {'mask': [mx0, my0, mx1, my1], 'prompt': prompt}
    if base and letters is not None: info['restored_outside_letters'] = True
    # 3) 文字の確認（ChatGPT に読ませて一字ずつ比べる）
    rc = os.path.join(wd, 'gpttext_read.jpg'); cv2.imwrite(rc, res[my0:my1, mx0:mx1], [cv2.IMWRITE_JPEG_QUALITY, 92])
    try: got = read_text(rc)
    except Exception as e: got = ''; info['read_error'] = str(e)[:200]
    info['read'] = got
    ok_text = bool(_norm(got) == _norm(text) and '?' not in got)
    if not ok_text and got:  # 読み間違い（余計な字を足すなど）があるので、もう一度だけ読ませる
        try: got2 = read_text(rc)
        except Exception: got2 = ''
        info['read2'] = got2
        if _norm(got2) == _norm(text) and '?' not in got2: ok_text = True; got = got2
    # 4) 顔・正面のチェック
    ok_face = True
    for f in fs:
        fx0, fy0, fx1, fy1 = [int(v) for v in f[:4]]
        a, b = im[fy0:fy1, fx0:fx1].astype(np.float32), res[fy0:fy1, fx0:fx1].astype(np.float32)
        if a.size and float(np.abs(a - b).mean()) > 2.0: ok_face = False
    # 文字のまわりが四角いプレートなどに塗りつぶされていないか（文字から離れた所は下地とほぼ同じはず）
    ok_bg = True
    if base and letters is not None:
        near = cv2.dilate(letters, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (int(bh * 0.08) | 1, int(bh * 0.08) | 1)))
        ring = (mask > 0) & (near == 0)
        if ring.sum() > 200:
            # 中央値で見る（文字が少しはみ出すのは可、プレートは全体が変わる：プレート118／よい例2〜11）
            dd = float(np.median(np.abs(res.astype(np.float32) - b0.astype(np.float32)).max(2)[ring]))
            info['bg_change'] = round(dd, 1); ok_bg = bool(dd < 30)
    import fronttext
    fr = fronttext.check(cv2.resize(res, (1440, 1024)))
    f0 = fronttext.check(cv2.resize(im, (1440, 1024)))   # 書体版と比べて悪くなっていなければよい（服のロゴなど元からある文字で落とさない）
    def _out(f): return max(0, 506 - (f.get('left') or 506)) + max(0, (f.get('right') or 923) - 923) if f.get('msg') else 0
    ok_front = _out(fr) <= _out(f0) + 8
    info.update(ok_text=ok_text, ok_face=ok_face, ok_front=ok_front, front=fr)
    ok = ok_text and ok_face and ok_front and ok_bg
    info['ok_bg'] = ok_bg
    cv2.imwrite(out, res if ok else im, [cv2.IMWRITE_JPEG_QUALITY, 95])
    info['ok'] = ok
    info['why'] = '' if ok else ('文字が依頼と違う（読み取り：%s）' % got.strip() if not ok_text else '顔が変わった' if not ok_face else '文字が正面・帯からはみ出した' if not ok_front else '文字のまわりが塗りつぶされた')
    json.dump(info, open(os.path.join(wd, 'gpttext.json'), 'w'), ensure_ascii=False, indent=1)
    return info


def glyph(base, out, text, style, **kw):
    """textlayer と同じ場所・大きさで、文字の形だけ（白・縁なし・影なし）を描いたマスク（0〜255）を out に書く"""
    import textlayer as T
    st = dict(T.STYLES[style.partition(':')[0]]); st.update(fill='#ffffff', stroke='', strokew=0, shadow='none'); st.pop('tshadow', None)
    T.STYLES['_glyph'] = st
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    blk = os.path.join(os.path.dirname(os.path.abspath(out)), '_black.jpg')
    cv2.imwrite(blk, np.zeros((H, W, 3), np.uint8))
    c0 = T._contrast; T._contrast = lambda *a, **k: None
    try: T.apply(blk, out, text, '_glyph', **kw)
    finally: T._contrast = c0
    g = cv2.imread(out, 0); cv2.imwrite(out, g); return out


def lock(base, glyph_png, out, text, wd):
    """文字の形は書体のまま（一字も崩れない）、金属の質感だけ ChatGPT に描かせる（2026-12-07 ダイヤモンド玲「文字が違う」）。
    ChatGPT の絵は書体の文字の形で切り抜いて使うので、字の形が変わることはない。文字の外は下地のまま。"""
    import gptfix
    os.makedirs(wd, exist_ok=True)
    b = cv2.imread(base).astype(np.float32); g = cv2.imread(glyph_png, 0).astype(np.float32) / 255
    A = g[:, :, None]
    flat = b * (1 - A) + np.array([90, 190, 230], np.float32) * A
    m = cv2.dilate((g > 0.3).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (25, 25)))
    ys, xs = np.where(m > 0); cx, cy = (xs.min() + xs.max()) // 2, (ys.min() + ys.max()) // 2
    sz = int(max(xs.max() - xs.min(), ys.max() - ys.min()) * 1.5) + 200
    bw, bh = (int(sz * 1.5), sz) if xs.max() - xs.min() > 1.3 * (ys.max() - ys.min()) else (sz, sz)
    x0 = int(np.clip(cx - bw // 2, 0, W - bw)); y0 = int(np.clip(cy - bh // 2, 0, H - bh))
    size = (1536, 1024) if bw > bh else (1024, 1024)
    p = ('This is part of a luxury champagne bottle label. The transparent area contains flat gold lettering. Repaint ONLY the lettering as polished metallic 3D gold lettering '
         'with beveled edges, highlights and depth. Keep exactly the same character shapes, outlines, stroke thickness and positions. Do not change anything else.')
    o = gptfix.gpt_patch(flat, m, (x0, y0, min(W, x0 + bw), min(H, y0 + bh)), size, p, wd, 'lock', 2.0)
    A2 = cv2.GaussianBlur(g, (0, 0), 0.8)[:, :, None]
    sh = (cv2.GaussianBlur(np.roll(g, max(4, int((ys.max() - ys.min()) * 0.03)), axis=0), (0, 0), 7) * 0.75)[:, :, None]
    res = b * (1 - sh); res = res * (1 - A2) + o * A2
    cv2.imwrite(out, np.clip(res, 0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 95])
    return {'ok': True, 'mode': 'lock', 'why': ''}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('src'); ap.add_argument('out'); ap.add_argument('--text', required=True)
    ap.add_argument('--box', required=True); ap.add_argument('--style', default=''); ap.add_argument('--dir'); ap.add_argument('--base', default=None)
    a = ap.parse_args()
    r = restyle(a.src, a.out, a.text, [int(v) for v in a.box.split(',')], a.style, a.dir, a.base)
    print(json.dumps({k: v for k, v in r.items() if k != 'prompt'}, ensure_ascii=False))


if __name__ == '__main__':
    main()
