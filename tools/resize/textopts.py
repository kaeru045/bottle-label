#!/usr/bin/env python3
"""リサイズ候補に「文字」があるとき：文字例を3案作って管理サイトに送り、「文字案選択」にする（画面で1つ選んでもらう）。

  python3 textopts.py DIR --cand ID --text 'Happy Birthday' --styles pirate,script,pop --spec '<spec>' --checks '<checks>' [--rotate -3,-4,-3] [--no-send]

DIR は finish.py の出力先（design.jpg・placement.json）。DIR/text1.jpg〜text3.jpg（2880×2048）を作る。
書体は背景に合わせて3つ選ぶ（`python3 textlayer.py --list` で20種類の一覧と、合う背景の目安）。日本語の文字は日本語可の書体から選ぶ。位置は人物の下（基本）。
--spec があれば、3案それぞれ提出用フォーマット（compose.py）まで作って送る（DIR/opt1〜3/）。画面で「案○にする」を押すと、その場で一覧に登録される。
--spec が無いときだけ、選ばれたあとに candidates.py chosen ID DIR/design.jpg → compose.py → register.py。
"""
import argparse, json, os, subprocess, sys
import cv2
from textlayer import apply, STYLES
from common import api, b64file

from textlayer import JPFONTS, has_jp, changes_case, EFFECTS
NAMES = {k: v['jp'] for k, v in STYLES.items()}
WIDTH = {'script': 2604, 'pop': 2436, 'gold': 2436, 'comic': 2436, 'luxury': 2436}  # 2026-10-29 にさらに1.4倍（ユーザー指定）。はみ出すときは下で縮める
WDEF = 2520

ap = argparse.ArgumentParser()
ap.add_argument('dir'); ap.add_argument('--cand', default=''); ap.add_argument('--text', required=True)
ap.add_argument('--styles', default='script,pop,gold'); ap.add_argument('--rotate', default='-3,-4,-3')
ap.add_argument('--no-send', action='store_true')
ap.add_argument('--spec', default=None, help='提出用の仕様（{"tag":..,"seal":..,"ribbon":..}）。あれば3案とも提出用まで作る')
ap.add_argument('--checks', default='[]'); ap.add_argument('--back', default='', help='裏の文字（compose.py --back へ渡す）'); ap.add_argument('--back-opt', default='{}', help='裏の文字の向き・書体・色（compose.py --back-opt）')
a = ap.parse_args()
styles = [s.strip() for s in a.styles.split(',') if s.strip()][:3]
rots = [float(v) for v in a.rotate.split(',')] + [-3] * 3
text = a.text.strip()
if '|' not in text and len(text) > 18 and ' ' in text:  # 長い文言は2行に
    sp = [i for i, c in enumerate(text) if c == ' ']; m = min(sp, key=lambda i: abs(i - len(text) / 2)); text = text[:m] + '|' + text[m + 1:]
two = '|' in text
res, opts = [], []
for i, st in enumerate(styles):
    st, _, eff = st.partition(':')  # 「luxury:shadow+glow」のように効果を足せる
    st = {v['jp']: k for k, v in STYLES.items()}.get(st, st)
    if st not in STYLES: sys.exit('不明な飾り方：' + st)
    if changes_case(st, text): sys.exit(f'{STYLES[st]["jp"]} は全部大文字に見える書体なので「{text}」には使えません（文字は変えない。別の書体を選ぶ）')
    if has_jp(text) and STYLES[st]['font'] not in JPFONTS: sys.exit(f'日本語の文字は {STYLES[st]["jp"]} では書けません（jpop / fude / wamodern / maru / kawaii / gokubuto / jgold / jplatinum / jrose から選ぶ）')
    out = os.path.join(a.dir, f'text{i + 1}.jpg')
    w = WIDTH.get(st, WDEF) * (0.62 if two else 1)
    r = apply(os.path.join(a.dir, 'design.jpg'), out, text, st, width=w, rotate=rots[i], effect=eff)
    for _ in range(8):  # 白い範囲からはみ出す・顔に重なるときは小さく
        if not (r['outside_safe'] or r['over_face']): break
        w *= 0.88; r = apply(os.path.join(a.dir, 'design.jpg'), out, text, st, width=w, rotate=rots[i], effect=eff)
    gtag = ''
    if os.environ.get('TEXT_GPT', '1') != '0':  # 書体の文字を ChatGPT で豪華に描き直す（2026-12-07 ユーザー指定）。文字・顔・正面のチェックに通らなければ書体のまま
        try:
            import gpttext, shutil
            shutil.copy(out, out.replace('.jpg', '_font.jpg'))
            dsn = os.path.join(a.dir, 'design.jpg'); wd = os.path.join(a.dir, f'gpt{i + 1}')
            # 日本語は ChatGPT が字を崩すので、字の形は書体のまま質感だけ描かせる（lock）。英字は自由に描かせ、読み取りで違えば lock（2026-12-07 ダイヤモンド玲「文字が違う」）
            g = {'ok': False} if has_jp(text) else gpttext.restyle(out.replace('.jpg', '_font.jpg'), out, text, r['text_box'], wd=wd, base=dsn)
            if not g.get('ok') and (has_jp(text) or str(g.get('why', '')).startswith('文字が依頼と違う')):
                gl = gpttext.glyph(dsn, os.path.join(wd, 'glyph.png'), text, st, width=w, rotate=rots[i], effect=eff)
                g = gpttext.lock(dsn, gl, out, text, wd)
            r['gpt'] = {k: g.get(k) for k in ('ok', 'why', 'read', 'mode')}
            if g.get('ok'): gtag = '・ChatGPT'
        except Exception as e:
            r['gpt'] = {'ok': False, 'why': 'ChatGPT が使えない：' + str(e)[:150]}
    pv = os.path.join(a.dir, f'text{i + 1}_preview.jpg')
    im = cv2.imread(out); cv2.imwrite(pv, cv2.resize(im, (900, 640), interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 82])
    r.update(style=st, width=round(w)); res.append(r)
    nm = NAMES.get(st, st) + (''.join('・' + EFFECTS[e][0] for e in eff.split('+') if e in EFFECTS) if eff else '') + gtag
    op = {'style': nm, 'design': b64file(out, f'文字案{i + 1}_{nm}デザイン画像.jpg'), 'preview': b64file(pv, f'文字案{i + 1}_{nm}_小.jpg')}
    if a.spec is not None:  # 提出用フォーマットまで作る
        od = os.path.join(a.dir, f'opt{i + 1}')
        c = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'compose.py'), out, '--spec', a.spec, '--checks', a.checks, '--back', a.back, '--back-opt', a.back_opt, '--out', od], capture_output=True, text=True)
        if c.returncode != 0: sys.exit('提出用が作れません：' + c.stderr[-500:])
        info = json.load(open(os.path.join(od, 'compose.json'))) if os.path.exists(os.path.join(od, 'compose.json')) else {}
        if os.path.exists(os.path.join(od, 'design_back.jpg')): op['design'] = b64file(os.path.join(od, 'design_back.jpg'), f'文字案{i + 1}_{nm}デザイン画像.jpg')
        op['submission'] = b64file(os.path.join(od, 'submission.jpg'), f'文字案{i + 1}_{nm}提出用.jpg')
        op['submissionPreview'] = b64file(os.path.join(od, 'submission_preview.jpg'), f'文字案{i + 1}_{nm}提出用_小.jpg')
        if os.path.exists(os.path.join(od, 'tag.png')): op['tag'] = b64file(os.path.join(od, 'tag.png'), f'文字案{i + 1}_{nm}タグ_' + (info.get('tagName') or '') + '.png')
        r['submission'] = os.path.join(od, 'submission.jpg')
    opts.append(op)
print(json.dumps(res, ensure_ascii=False))
if a.cand and not a.no_send:
    print(json.dumps(api({'action': 'resizeTextOptions', 'id': a.cand, 'options': opts}), ensure_ascii=False))
