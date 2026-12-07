#!/usr/bin/env python3
"""テンプレのPSDを、レイヤーごとの PNG（キャンバスの大きさに切り抜いたもの）と layers.json に書き出す。
大きいPSD（数百MB、キャンバスよりはるかに大きい飾りレイヤー入り）でもメモリを使いすぎないよう、1枚ずつ読んで切り抜いてすぐ捨てる。
Mac mini（ダウンロードしたPSDがある所）で動かし、できた PNG だけをクラウドに持ってきて psdmake.py で合成する。

  python3 psd_export.py E-273.psd OUTDIR [--scale 0.5]
"""
import argparse, gc, json, os, sys
from psd_tools import PSDImage
from PIL import Image


def role(path):
    p = '/'.join(path)
    if '人物' in p: return 'person'
    if '文字' in p: return 'text'
    if 'GUIDE' in p.upper(): return 'skip'
    return None


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('psd'); ap.add_argument('out'); ap.add_argument('--scale', type=float, default=1.0)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    psd = PSDImage.open(a.psd)
    W, H = psd.size; sc = a.scale
    items = []; seen_person = [False]

    def walk(group, path, vis, op):
        for l in group:
            v = vis and l.visible
            o = op * (l.opacity / 255.0)
            pth = path + [l.name]
            r = role(pth)
            if l.is_group():
                # PASS_THROUGH 以外の描画モードのグループは中を平らにして1枚にする
                if l.blend_mode.name not in ('PASS_THROUGH',) and v and r is None:
                    emit(l, pth, v, o, flat=True); continue
                walk(l, pth, v, o); continue
            emit(l, pth, v, o)

    def emit(l, pth, v, o, flat=False):
        r = role(pth)
        if r == 'person': seen_person[0] = True
        ent = dict(name=l.name, path=pth, role=r or ('above' if seen_person[0] else 'below'), kind=l.kind,
                   blend=l.blend_mode.name, opacity=round(o, 4), visible=bool(v), clip=bool(getattr(l, 'clipping_layer', False)))
        if l.kind == 'type':
            try: ent['text'] = l.text
            except Exception: pass
        ent['bbox'] = list(l.bbox)
        if v and r not in ('skip',) and l.kind != 'type' or (v and l.kind == 'type'):
            try:
                im = l.composite() if flat else l.topil()
                if im is not None:
                    x0, y0 = l.left, l.top
                    if flat: x0, y0 = l.bbox[0], l.bbox[1]
                    # キャンバスに切り抜く
                    cx0, cy0 = max(0, -x0), max(0, -y0)
                    cx1, cy1 = min(im.width, W - x0), min(im.height, H - y0)
                    if cx1 > cx0 and cy1 > cy0:
                        im = im.crop((cx0, cy0, cx1, cy1)).convert('RGBA')
                        # レイヤーマスク
                        if l.mask is not None and not flat and getattr(l.mask, 'disabled', False) is False:
                            try:
                                m = l.mask.topil()
                                if m is not None:
                                    full = Image.new('L', (W, H), l.mask.background_color if hasattr(l.mask, 'background_color') else 0)
                                    full.paste(m, (l.mask.left, l.mask.top))
                                    mm = full.crop((x0 + cx0, y0 + cy0, x0 + cx1, y0 + cy1))
                                    al = Image.fromarray(__import__('numpy').minimum(__import__('numpy').array(im.split()[3]), __import__('numpy').array(mm)))
                                    im.putalpha(al)
                            except Exception as e:
                                ent['mask_err'] = str(e)[:80]
                        pos = (x0 + cx0, y0 + cy0)
                        if sc != 1.0:
                            im = im.resize((max(1, round(im.width * sc)), max(1, round(im.height * sc))), Image.LANCZOS)
                            pos = (round(pos[0] * sc), round(pos[1] * sc))
                        fn = '%03d.png' % len(items)
                        im.save(os.path.join(a.out, fn)); ent.update(file=fn, pos=list(pos))
                del im
            except Exception as e:
                ent['err'] = str(e)[:120]
        items.append(ent); gc.collect()

    walk(psd, [], True, 1.0)
    # 見本（PSDに入っているプレビュー＝文字の見た目の見本）
    try:
        pv = psd.topil()
        if pv is not None:
            pv.convert('RGB').resize((round(W * sc), round(H * sc)), Image.LANCZOS).save(os.path.join(a.out, 'preview.jpg'), quality=90)
    except Exception: pass
    json.dump(dict(size=[round(W * sc), round(H * sc)], layers=items), open(os.path.join(a.out, 'layers.json'), 'w'), ensure_ascii=False, indent=1)
    print(len(items), 'layers')


if __name__ == '__main__':
    main()
