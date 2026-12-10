#!/usr/bin/env python3
"""背景の描き足しを ChatGPT（gpt-image-2 の画像編集＋マスク）で行う（2026-12-10 ユーザー指定「背景の書き足しをGPTにして」。Adobe 生成拡張の代わり）。

  python3 gptexpand.py DIR [--quality high] [--hint '元の背景の説明']   → DIR/gpt_gen.jpg（2880×2048）
  続けて python3 finish.py DIR DIR/gpt_gen.jpg（元の画素を重ね直す。今までと同じ）

DIR は place.py の出力先（input.png・placement.json）。
キャンバス（2880×2048）を 1536×1024 の比率に左右へ少し足して縮小し、input.png の外側だけをマスクで描かせる。
描かせた結果は finish.py が元の画素を重ね直すので、人物・文字・ロゴは描き直されない。
"""
import argparse, json, os, sys
import cv2, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import openai_api  # noqa: E402

PROMPT = ('Outpainting. The transparent areas of this image must be filled by naturally extending the existing background '
          '(same colors, light, texture, pattern, blur and perspective), as if the photo/design had been taken wider. '
          'Do not change anything in the visible (non-transparent) area. Do not add new people, hands, arms, faces, text, '
          'letters, logos, frames, borders or objects that are not already in the image. No seams.')


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('dir'); ap.add_argument('--quality', default='high'); ap.add_argument('--hint', default='')
    a = ap.parse_args()
    pl = json.load(open(os.path.join(a.dir, 'placement.json')))
    W, H = pl['canvas']; dx0, dy0, dx1, dy1 = pl['dst']
    inp = cv2.imread(os.path.join(a.dir, 'input.png'))
    # 1.5 の比率にするため左右に足す
    TW = round(H * 1.5); pad = (TW - W) // 2
    can = np.zeros((H, TW, 4), np.uint8)
    can[dy0:dy1, pad + dx0:pad + dx1, :3] = cv2.resize(inp, (dx1 - dx0, dy1 - dy0))
    can[dy0:dy1, pad + dx0:pad + dx1, 3] = 255
    # つなぎ目を自然にするため、内側に少し食い込んで描かせる（finish.py が元の画素を戻す）
    m = can[..., 3].copy(); m = cv2.erode(m, np.ones((9, 9), np.uint8))
    img = can.copy(); img[..., 3] = m
    small = cv2.resize(img, (1536, 1024), interpolation=cv2.INTER_AREA)
    pi = os.path.join(a.dir, 'gpt_in.png'); cv2.imwrite(pi, small)
    po = os.path.join(a.dir, 'gpt_out.png')
    pr = PROMPT + (' Background: ' + a.hint if a.hint else '')
    openai_api.edit(pr, po, [pi], mask=pi, size='1536x1024', quality=a.quality)
    g = cv2.imread(po)
    if g is None: sys.exit('GPTの結果が読めません')
    g = cv2.resize(g, (TW, H), interpolation=cv2.INTER_CUBIC)[:, pad:pad + W]
    out = os.path.join(a.dir, 'gpt_gen.jpg'); cv2.imwrite(out, g, [cv2.IMWRITE_JPEG_QUALITY, 95])
    print(json.dumps({'gen': out}, ensure_ascii=False))


if __name__ == '__main__':
    main()
