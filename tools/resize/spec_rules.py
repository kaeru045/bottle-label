#!/usr/bin/env python3
"""Asanaのタスク（名前・仕様欄・説明）から、提出用フォーマットのオプション（spec・checks）を決める（2026-11-13 ユーザー指定：
リボンやデコのオプションが反映されていないことが多いので直す）。どの自動処理も spec を自分で書かず、これの出力を使う。

  python3 spec_rules.py --name 'タスク名' --field '仕様欄' --notes '説明文' [--spec '{"seal":"sl_lx_auto"}'] [--checks '[]']
  → {"spec": {...}, "checks": [...], "why": ["リボン：🎀→水色", ...]}

決まり
- タグ：タスク名に♨️、または名前・仕様・説明に「タグ」。形はタグとして書かれた語だけ見る（ハートタグ・アクリルタグ：ハート→heart／ねこタグ→cat／くまタグ→bear／月タグ→moon／ボトルタグ・ボトル型・アクリルタグ：ボトル→tagbody／ほか→square）。形が複数なら why に⚠️。 タスク名に♨️が無く「タグなし」「タグ無し」「タグ不要」「【タグの有無】無」があればタグを付けない。
- ネックシール：白→sl_lx_white／黒→sl_lx_black／金→sl_lx_gold／銀→sl_lx_silver／ほか→sl_lx_auto（「ネックシール」の近くの色だけ見る）。
- リボン：タスク名に🎀、または仕様・説明に「リボン」。色 赤→#b3171c／ピンク→#f4a3c0／黄→#f6d93a／白→#f1f1f1／黒→#222222／ほか・指定なし→orig（水色）。
- デコ：仕様・説明に「デコ」（「デコ物」は除く）→ checks に decoChira（ボトル全体に散らす）。「ネックデコ」「ネックにデコ」→ decoNeck も。
- ネック（キャップ・塗装）の色：「ネックキャップ黒」「ネック塗装 白」など → neck nk_black／nk_white／nk_gold／nk_silver、ピンク・赤・青などは tint。
- タグシール：「タグシール黒／ピンク／白」→ tseal。
渡した spec・checks は残し、足りないものだけ足す（ただしタスクに書かれた色と違う色は書かれた方に直す）。
"""
import argparse, json, re

RIBBON = [('赤', '#b3171c'), ('レッド', '#b3171c'), ('ピンク', '#f4a3c0'), ('黄', '#f6d93a'), ('イエロー', '#f6d93a'), ('白', '#f1f1f1'), ('ホワイト', '#f1f1f1'),
          ('黒', '#222222'), ('ブラック', '#222222'), ('水色', 'orig'), ('青', 'orig'), ('ブルー', 'orig')]
SEAL = [('白', 'sl_lx_white'), ('ホワイト', 'sl_lx_white'), ('黒', 'sl_lx_black'), ('ブラック', 'sl_lx_black'), ('金', 'sl_lx_gold'), ('ゴールド', 'sl_lx_gold'),
        ('銀', 'sl_lx_silver'), ('シルバー', 'sl_lx_silver')]
NECK = [('黒', 'nk_black'), ('ブラック', 'nk_black'), ('白', 'nk_white'), ('ホワイト', 'nk_white'), ('金', 'nk_gold'), ('ゴールド', 'nk_gold'), ('銀', 'nk_silver'),
        ('シルバー', 'nk_silver'), ('ピンク', 'tint:#e8a0b4'), ('赤', 'tint:#d43a4a'), ('レッド', 'tint:#d43a4a'), ('黄', 'tint:#e9b84a'), ('緑', 'tint:#5fae6e'),
        ('水色', 'tint:#7fc4e8'), ('青', 'tint:#3d6fd1'), ('ブルー', 'tint:#3d6fd1'), ('紺', 'tint:#2b3a67'), ('ネイビー', 'tint:#2b3a67'), ('紫', 'tint:#9a6fc8'), ('パープル', 'tint:#9a6fc8')]
TSEAL = [('黒', 'tagseal_black'), ('ブラック', 'tagseal_black'), ('ピンク', 'tagseal_pink'), ('白', 'tagseal_white'), ('ホワイト', 'tagseal_white')]


def color_after(text, key, table, span=8):
    """「key」のすぐ後（span文字以内、区切り記号まで）にある色"""
    for m in re.finditer(key, text):
        seg = re.split(r'[/／、,，\n・]', text[m.end():m.end() + span])[0]
        seg = re.sub(r'^[\s（(:：]*', '', seg)
        for w, v in table:
            if w in seg: return v
    return None


# 2026-12-01 ユーザー指定（ハートタグ・ボトルタグのミスが多い）：
# ・「ボトルタグ」「アクリルタグ：ボトル」「🍾タグ」もボトル型（以前は「ボトル型」だけで、ほかはスクエアになっていた）
# ・ハートは「ハートタグ」「アクリルタグ：ハート」「キーホルダーハート」など“タグの形”として書かれたときだけ（店名の♡などで誤ってハートにしない）
# ・「月タグ⇨猫タグへ修正」のような書き換えは後の方
# ・形が複数（例：ねこタグ35／ハートタグ10）のときは why に⚠️を出す
TAGJP = {'heart': 'ハート', 'cat': 'ねこ', 'bear': 'くま', 'moon': '月', 'tagbody': 'ボトル型', 'square': 'スクエア'}
TAGPAT = [
    ('tagbody', r'ボトル型|ボトルタグ|ボトルの?タグ|🍾タグ|アクリルタグ\s*[：:]\s*ボトル|タグ\s*[：:（(]\s*ボトル'),
    ('heart', r'ハート型|ハートタグ|ハートの?タグ|アクリルタグ\s*[：:]\s*ハート|タグ\s*[：:（(]\s*ハート|キーホルダー\s*ハート|♡タグ'),
    ('cat', r'猫タグ|ねこタグ|ネコタグ|猫の?タグ|🐱タグ|キャット|猫型|アクリルタグ\s*[：:]\s*(?:ネコ|猫|ねこ)|タグ\s*[：:（(]\s*(?:ネコ|猫|ねこ)'),
    ('bear', r'くまタグ|熊タグ|クマタグ|くまの?タグ|🐻タグ|ベア|くま型|アクリルタグ\s*[：:]\s*(?:クマ|くま|熊)|タグ\s*[：:（(]\s*(?:クマ|くま|熊)|タグの形\s*[→：:]\s*(?:クマ|くま|熊)'),
    ('moon', r'月タグ|月の?タグ|🌙タグ|ムーン|アクリルタグ\s*[：:]\s*月|タグ\s*[：:（(]\s*月'),
    ('square', r'スクエア|タグ四角|四角タグ|四角の?タグ|アクリルタグ\s*[：:]\s*四角'),
]


def tag_kinds(text):
    """文章に出てくるタグの形を、出てきた順に（重複なし）。「Aタグ⇨Bタグへ修正」の A は除く"""
    text = (text or '').replace('たぐ', 'タグ')
    for w, k in [('ハート', 'ハートタグ'), ('(?:ネコ|猫|ねこ)', '猫タグ'), ('(?:クマ|くま|熊)', 'くまタグ'), ('月', '月タグ'), ('ボトル', 'ボトルタグ'), ('(?:スクエア|四角)', 'スクエア')]:
        text = re.sub(r'タグの(?:形|種類)\s*[→：:は=＝]\s*' + w, k, text)  # 「タグの形→ハート」
    for m in re.finditer(r'(\S{1,6}タグ)\s*(?:[⇨→➡]|から)\s*(\S{1,6}タグ)', text):
        text = text.replace(m.group(1), '', 1)
    found = []
    for k, p in TAGPAT:
        for m in re.finditer(p, text): found.append((m.start(), k))
    out = []
    for _, k in sorted(found):
        if k not in out: out.append(k)
    return out


def block_kinds(notes, hint):
    """説明を案件ごとの段落（ーーー／■／・／⬇️ 区切り）に分け、hint（'|'区切り：添付のasset_id、名前、#04876-1 など）を含む段落のタグの形"""
    keys = [k.strip() for k in re.split(r'[|｜]', hint or '') if len(k.strip()) >= 2]
    if not keys: return tag_kinds(hint or '')
    blocks = re.split(r'\n(?=\s*(?:ー{5,}|-{5,}|■|・|⬇️))', notes or '')
    for b in blocks:
        if any(k in b for k in keys):
            k = tag_kinds(b)
            if k: return k
    # 段落の中に画像リンクだけがあり、形はその前の段落に書かれていることがある
    for i, b in enumerate(blocks):
        if any(k in b for k in keys) and i > 0:
            k = tag_kinds(blocks[i - 1])
            if k: return k
    return []


def derive(name='', field='', notes='', spec=None, checks=None, hint=''):
    spec = dict(spec or {}); checks = list(checks or []); why = []
    body = (field or '') + '\n' + (notes or '')
    allt = (name or '') + '\n' + body
    # タグ
    import re as _re
    notag = '♨' not in (name or '') and _re.search(r'タグ(なし|無し|不要)|タグの有無\s*[】：:]?\s*(無|なし)', allt)
    if notag: why.append('タグなし')
    elif '♨' in (name or '') or 'タグ' in allt or 'たぐ' in allt or 'キーホルダー' in allt:
        kinds = tag_kinds(allt)
        if not kinds: kinds = ['square']
        pick = kinds[0]
        if len(kinds) > 1:
            h = block_kinds(notes, hint)  # その案件（添付のasset_id・名前・#注文-枝番）が書かれた段落のタグの形
            if h and h[0] in kinds: pick = h[0]; why.append('タグが複数（%s）：この案件の段落から%s' % ('・'.join(TAGJP[x] for x in kinds), TAGJP[pick]))
            else:
                if spec.get('tag') in kinds: pick = spec['tag']
                why.append('⚠️タグが複数（%s）：%sにしたので確認' % ('・'.join(TAGJP[x] for x in kinds), TAGJP[pick]))
        if spec.get('tag') != pick and not (len(kinds) > 1 and spec.get('tag') in kinds):
            why.append('タグ：%s' % pick); spec['tag'] = pick
    # ネックシール
    s = color_after(allt, r'ネックシール', SEAL)
    if s and spec.get('seal') != s: spec['seal'] = s; why.append('ネックシール：' + s)
    spec.setdefault('seal', 'sl_lx_auto')
    # リボン
    if '🎀' in (name or '') or re.search(r'リボン', body):
        c = color_after(body, r'リボン', RIBBON) or color_after(name or '', r'🎀', RIBBON, 3)
        if c is None and spec.get('ribbon') not in (None, '', 'none'): c = spec['ribbon']
        c = c or 'orig'
        if spec.get('ribbon') != c: spec['ribbon'] = c; why.append('リボン：' + c)
    # デコ
    if re.search(r'デコ(?!物|レーションなし)', body) or re.search(r'デコ(?!物)', name or ''):
        if re.search(r'ネック(に|の)?デコ|デコ[（(]?ネック', allt):
            if 'decoNeck' not in checks: checks.append('decoNeck'); why.append('デコ：ネック')
        if 'decoChira' not in checks: checks.append('decoChira'); why.append('デコ：チラシ')
    # ネックの色
    n = color_after(body, r'ネックキャップ', NECK) or color_after(body, r'ネック塗装', NECK) or color_after(body, r'キャップ', NECK, 4)
    if n and spec.get('neck') != n: spec['neck'] = n; why.append('ネック：' + n)
    # タグシール
    t = color_after(body, r'タグシール', TSEAL)
    if t and spec.get('tseal') != t: spec['tseal'] = t; why.append('タグシール：' + t)
    return spec, checks, why


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--name', default=''); ap.add_argument('--field', default=''); ap.add_argument('--notes', default='')
    ap.add_argument('--hint', default=''); ap.add_argument('--spec', default='{}'); ap.add_argument('--checks', default='[]')
    a = ap.parse_args()
    sp, ch, why = derive(a.name, a.field, a.notes, json.loads(a.spec or '{}'), json.loads(a.checks or '[]'), a.hint)
    print(json.dumps({'spec': sp, 'checks': ch, 'why': why}, ensure_ascii=False))
