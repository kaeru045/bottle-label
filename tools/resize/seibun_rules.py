#!/usr/bin/env python3
"""成分表（お酒の裏ラベル）を入れるかどうかと、どのお酒の成分表かを、Asanaのタスク（名前・仕様欄・説明）から決める。
2026-12-15 ユーザー指定「成分表を希望の時は自動で入れられるようにして」。元データは Google ドライブ
https://drive.google.com/drive/folders/12caNBpqHcvScRCB-c5Twb_GT4jTt26-H （画像を seibun/ に入れた）。
置き場所（ユーザー指定）：裏（デザインの左右の端＝背面）の下の方、元の画像のまま（白い紙のラベル風）。

  python3 seibun_rules.py --name 'タスク名' --notes '説明' [--field '仕様欄'] [--hint '案件の段落を探す語|…']
  → {"key": "elipe", "file": ".../seibun/elipe.jpg", "why": "…"}（成分表が要らなければ key は空）

決まり
- 「成分表」の文字があれば入れる（「成分表剥がさなくて大丈夫」「裏面成分表…はがさない」は元のボトルの話なので入れない）。
- お酒は「成分表」の直前（同じ行）の銘柄 → 無ければ同じ段落 → タスク全体の銘柄の順に探す。
  🍼・ノンアル → 朝日ノンアル（白。「レッド」「赤」の指定があれば赤）。
- 段落ごとにお酒が違う依頼（例：🍼ノンアル成分表必須／エリップ成分表必須）は hint（添付の asset_id や名前）でその案件の段落を選ぶ。
- 銘柄が分からない・「LED成分表」など画像が無いときは key を空にして why に⚠️（作る人に確認してもらう）。
"""
import argparse, json, os, re

HERE = os.path.dirname(os.path.abspath(__file__))
# (キー, 探す語の正規表現) 先に書いたものを優先
BRANDS = [
    ('comte_rose', r'コント[^\n]{0,12}ロゼ|ロゼ[^\n]{0,4}コント'),
    ('comte_blanc', r'コント|ヌフシャテル'),
    ('elipe', r'エリップ|[ÉE]LIPE'),
    ('patagon', r'パタゴン|PATAG'),
    ('lushas', r'ラシャス'),
    ('larus', r'ラルス|LARUS'),
    ('ice', r'アンジュエール|アイス'),
    ('cantia', r'カンティア'),
    ('tentador', r'テンタドール'),
    ('ousama', r'王様|アーチ'),
    ('nonal_red', r'(?:ノンアル|🍼)[^\n]{0,6}(?:赤|レッド|red)|(?:赤|レッド)[^\n]{0,4}ノンアル'),
    ('nonal_white', r'ノンアル|🍼'),
]
NAMEJP = {'comte_rose': 'コント・ロゼ', 'comte_blanc': 'コント（白）', 'elipe': 'エリップ', 'patagon': 'パタゴン', 'lushas': 'ラシャス', 'larus': 'ラルス',
          'ice': 'アイス', 'cantia': 'カンティア', 'tentador': 'テンタドール', 'ousama': '王様の涙（アーチ）', 'nonal_red': 'ノンアル（赤）', 'nonal_white': 'ノンアル（白）'}
NO = r'成分表[^\n]{0,10}(?:剥が|はが|そのまま)|(?:剥が|はが)[^\n]{0,6}成分表'


def brand(text):
    best = None
    for k, p in BRANDS:
        for m in re.finditer(p, text or '', re.I):
            if best is None or m.start() > best[0] or (m.start() == best[0] and False): best = (m.start(), k)
    return best[1] if best else ''


def brand_first(text):
    for k, p in BRANDS:
        if re.search(p, text or '', re.I): return k
    return ''


def wants(text):
    t = re.sub(NO, '', text or '')
    return '成分表' in t


def decide(name='', field='', notes='', hint=''):
    allt = '\n'.join([name or '', field or '', notes or ''])
    if not wants(allt): return {'key': '', 'file': '', 'why': ''}
    keys = [k.strip() for k in re.split(r'[|｜]', hint or '') if len(k.strip()) >= 2]
    blocks = re.split(r'\n(?=\s*(?:ー{5,}|-{5,}|■|・|⬇️|[0-9]️⃣))', notes or '')
    mine = [b for b in blocks if keys and any(k in b for k in keys)]
    k = ''
    # 1. その案件の段落の「成分表」の行
    for b in mine + [allt]:
        for line in b.split('\n'):
            if '成分表' in line and not re.search(NO, line):
                k = brand(line[:line.index('成分表')]) or brand(line)
                if k: break
        if k: break
        if b is not allt:
            k = brand_first(b)
            if k: break
    # 2. 段落の指定が無く、お酒が複数あるときは⚠️
    found = []
    for line in allt.split('\n'):
        if '成分表' in line and not re.search(NO, line):
            x = brand(line[:line.index('成分表')]) or brand(line)
            if x and x not in found: found.append(x)
    why = ''
    if not k: k = brand_first(allt)
    if not k: return {'key': '', 'file': '', 'why': '⚠️成分表の希望あり：お酒の種類が分からないので入れていません'}
    if len(found) > 1 and not mine: why = '⚠️成分表のお酒が複数（%s）：%sにしたので確認' % ('・'.join(NAMEJP[x] for x in found), NAMEJP[k])
    else: why = '成分表：' + NAMEJP[k]
    return {'key': k, 'file': os.path.join(HERE, 'seibun', k + '.jpg'), 'why': why}


def place(design, label, logo_bottom=None):
    """デザイン画像（BGR, 1440×1024 か 2880×2048）の裏（左右の端をつないだ所）の下の方に成分表を貼る。
    幅は最大300px・高さは最大330px（1440×1024換算）、下端は 900px（下の帯 917px より上）。左右の端にまたがるので半分ずつ貼る。
    白いふち（4px）を付けて紙のラベルらしくする。返り値：(画像, 上端y(1440換算), 下端y)"""
    import cv2, numpy as np
    H, W = design.shape[:2]; s = W / 1440.0
    lab = label
    h0, w0 = lab.shape[:2]
    k = min(300 / w0, 330 / h0)
    w, h = max(2, int(round(w0 * k * s))) // 2 * 2, int(round(h0 * k * s))
    lab = cv2.resize(lab, (w, h), interpolation=cv2.INTER_AREA)
    pad = int(round(4 * s))
    lab = cv2.copyMakeBorder(lab, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=(255, 255, 255))
    h, w = lab.shape[:2]; w -= w % 2
    lab = lab[:, :w]
    y1 = int(round(900 * s)); y0 = y1 - h
    out = design.copy()
    half = w // 2
    out[y0:y1, W - half:W] = lab[:, :half]   # 右端（裏の左半分）
    out[y0:y1, 0:half] = lab[:, half:]       # 左端（裏の右半分）
    return out, y0 / s, y1 / s


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--name', default=''); ap.add_argument('--field', default=''); ap.add_argument('--notes', default=''); ap.add_argument('--hint', default='')
    a = ap.parse_args()
    print(json.dumps(decide(a.name, a.field, a.notes, a.hint), ensure_ascii=False))
