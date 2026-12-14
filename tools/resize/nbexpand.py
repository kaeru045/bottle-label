#!/usr/bin/env python3
"""背景の描き足しをナノバナナで行う（2026-12-14 ユーザー指定「背景書き足しはナノバナナで」。gptexpand.py の代わり）。

  python3 nbexpand.py DIR [--hint '元の背景の説明']   → DIR/gpt_gen.jpg（2880×2048。finish.py にそのまま渡せる名前）
  続けて python3 finish.py DIR DIR/gpt_gen.jpg（元の画素を重ね直すので、人物・顔・文字は描き直さない）

ナノバナナはマスクを使えないので、input.png の外側を灰色にした 3:2 の画像を渡し、灰色の所だけ背景で埋めさせる。
ずれ・拡大は finish.py が位置合わせで直す。最後に必ず check.py one で顔を確かめる。
"""
import argparse, json, os, sys
import cv2, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nb_api  # noqa: E402

PROMPT = ('Outpainting task. This image contains a photo/design placed in the middle; the flat neutral gray areas around it are EMPTY. '
          'Fill ONLY the gray areas by naturally extending the existing background of the photo (same colors, light, texture, pattern, blur, '
          'perspective), as if it had been shot wider. Keep the existing photo area exactly as it is: same position, same size, do not move, '
          'crop, zoom or redraw it. Never change any person\'s face, hair, body or clothes. Do not add new people, hands, arms, faces, text, '
          'letters, logos, frames, borders or objects that are not already in the image. No visible seams, no gray left.')


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('dir'); ap.add_argument('--hint', default='')
    a = ap.parse_args()
    pl = json.load(open(os.path.join(a.dir, 'placement.json')))
    W, H = pl['canvas']; dx0, dy0, dx1, dy1 = pl['dst']
    inp = cv2.imread(os.path.join(a.dir, 'input.png'))
    TW = round(H * 1.5); pad = (TW - W) // 2
    can = np.full((H, TW, 3), 128, np.uint8)
    can[dy0:dy1, pad + dx0:pad + dx1] = cv2.resize(inp, (dx1 - dx0, dy1 - dy0))
    pi = os.path.join(a.dir, 'nb_in.jpg'); cv2.imwrite(pi, cv2.resize(can, (1536, 1024), interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 92])
    po = os.path.join(a.dir, 'nb_out.png')
    nb_api.gen(PROMPT + (' Background: ' + a.hint if a.hint else ''), po, [pi], ar='3:2')
    g = cv2.imread(po)
    if g is None: sys.exit('ナノバナナの結果が読めません')
    g = cv2.resize(g, (TW, H), interpolation=cv2.INTER_CUBIC)
    # ナノバナナは写真の位置・大きさを少し変えることがあるので、写真の部分の特徴点で元の位置に合わせ直す
    try:
        sift = cv2.SIFT_create(4000); gr = lambda x: cv2.cvtColor(x, cv2.COLOR_BGR2GRAY)
        mk = np.zeros((H, TW), np.uint8); mk[dy0 + 20:dy1 - 20, pad + dx0 + 20:pad + dx1 - 20] = 255
        k1, d1 = sift.detectAndCompute(gr(g), None); k2, d2 = sift.detectAndCompute(gr(can), mk)
        mt = [p for p, q in cv2.BFMatcher().knnMatch(d1, d2, k=2) if p.distance < 0.75 * q.distance]
        A, inl = cv2.estimateAffinePartial2D(np.float32([k1[p.queryIdx].pt for p in mt]), np.float32([k2[p.trainIdx].pt for p in mt]), method=cv2.RANSAC, ransacReprojThreshold=3)
        if A is not None and inl is not None and int(inl.sum()) >= 20:
            g = cv2.warpAffine(g, A, (TW, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
            print(json.dumps({'align': np.round(A, 3).tolist(), 'inliers': int(inl.sum())}), file=sys.stderr)
    except Exception as e:
        print('位置合わせ失敗: %s' % e, file=sys.stderr)
    g = g[:, pad:pad + W]
    out = os.path.join(a.dir, 'gpt_gen.jpg'); cv2.imwrite(out, g, [cv2.IMWRITE_JPEG_QUALITY, 95])
    print(json.dumps({'gen': out, 'by': 'nanobanana'}, ensure_ascii=False))


if __name__ == '__main__':
    main()
