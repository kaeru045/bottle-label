#!/usr/bin/env python3
"""提出用フォーマット（このリポジトリの index.html）をヘッドレスブラウザで動かし、提出用 JPG・プレビュー・タグ画像を作る。
管理サイトの自動登録（registerToSite）と同じ手順：デザイン画像を入れる → 仕様のラジオを押す → チェックを入れる → 書き出す。

  python3 compose.py DESIGN.jpg --spec '{"tag":"heart","seal":"sl_lx_white"}' [--checks '["decoNeck"]'] [--back '酒を飲むなら、|粋に飲め'] --out DIR [--html ../../index.html]

出力：DIR/submission.jpg、DIR/submission_preview.jpg（長辺1100）、DIR/tag.png（タグがあるとき）、DIR/compose.json
--back（Asanaの「裏：〇〇」の文字。一字も変えない。「|」で改行）があると、提出用の裏（ロゴの位置）に文字を入れ、
--back-opt '{"dir":"v|h|r|auto","font":"<書体キー>","color1":"#..","color2":"#..","stroke":"#.."}'（省略可。色を省くとデザインの色から自動、書体キーは提出用ツールの BACKFONTS）。
同じ文字が入ったデザイン画像を DIR/design_back.jpg に書く（register.py はこれがあれば design.jpg の代わりに送る）。
--tag-adj '{"x":0,"y":0,"z":50,"r":270}' … タグ内の画像の位置（提出用ツールの「タグ内の画像の位置」と同じ：x 左右・y 上下 -50〜50〈＋で右・上〉、z 大きさ% 10〜150〈50＝枠をちょうど覆う〉、r 回転 0／90／180／270〈「タグ画像は横で」＝横長のデザインを横向きのまま入れる→270〉）。
  修正依頼「タグに人物が収まるように」などで使う。DIR/tag.png を見て人物（頭〜体）がタグの形に入るよう x・z を決める。
"""
import argparse, asyncio, base64, json, os, sys
from playwright.async_api import async_playwright

ap = argparse.ArgumentParser()
ap.add_argument('design'); ap.add_argument('--spec', default='{}'); ap.add_argument('--checks', default='[]'); ap.add_argument('--back', default=''); ap.add_argument('--back-opt', default='{}'); ap.add_argument('--out', required=True)
ap.add_argument('--back-logo', default='', help='裏（ロゴの位置）に入れるロゴ画像（透過PNG）。省略時は shop_rules.py が店名・タスク名から決める（ミルドラ＝MILDROUS のロゴ、2026-11-23）')
ap.add_argument('--shop', default='', help='店名（shop_rules.py で裏のロゴを決める）')
ap.add_argument('--no-back-logo', action='store_true', help='店のロゴを入れない')
ap.add_argument('--task', default='', help='Asanaのタスク {"name":..,"field":仕様欄,"notes":説明}。あれば spec_rules.py でリボン・デコ・タグなどの足りないオプションを足す（2026-11-13）')
ap.add_argument('--tag-adj', default='', help='タグ内の画像の位置 {"x":左右,"y":上下,"z":大きさ%%}')
ap.add_argument('--no-fit', action='store_true', help='（互換用・既定で縮めない）')
ap.add_argument('--fit', action='store_true', help='文字だけを縮めて正面に収める（fitfront.py）。2026-11-22〜既定では使わない：文字の枠が崩れ・汚れが残るため。はみ出しはデザイン全体を縮めて背景を生成拡張で広げる（スキル orishan-front-fit）')
ap.add_argument('--tag-img', default='', help='タグの中身に使う別データ（キーホルダーのデザインなど）。省略時はデザインと同じフォルダ・--out の tag_src.jpg があればそれ（2026-12-02）')
ap.add_argument('--no-tag-img', action='store_true', help='tag_src.jpg を使わない')
ap.add_argument('--seibun', default='', help='成分表のお酒のキー（seibun_rules.py の BRANDS：elipe・lushas・nonal_white など）。省略時は --task から自動（2026-12-15）')
ap.add_argument('--no-seibun', action='store_true', help='成分表を入れない')
ap.add_argument('--html', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'index.html'))
a = ap.parse_args()
spec, checks = json.loads(a.spec), json.loads(a.checks)
why = []
if a.task.strip():
    from spec_rules import derive
    _t = json.loads(a.task); spec, checks, why = derive(_t.get('name', ''), _t.get('field', ''), _t.get('notes', ''), spec, checks, _t.get('hint', ''))  # hint：添付のasset_id・名前（タグの形が複数の依頼用）
if not a.tag_adj.strip() and spec.get('tagAdj'): a.tag_adj = json.dumps(spec['tagAdj'])  # 形の指定なしのタグは横向き（spec_rules）
os.makedirs(a.out, exist_ok=True)
# 成分表（2026-12-15 ユーザー指定「成分表を希望の時は自動で入れられるようにして」）：裏（左右の端）の下の方に元の画像のまま貼る
seibun = None
if not a.no_seibun:
    import seibun_rules as _sr
    if a.seibun: seibun = {'key': a.seibun, 'file': os.path.join(_sr.HERE, 'seibun', a.seibun + '.jpg'), 'why': '成分表：' + _sr.NAMEJP.get(a.seibun, a.seibun)}
    elif a.task.strip():
        _t = json.loads(a.task); seibun = _sr.decide(_t.get('name', ''), _t.get('field', ''), _t.get('notes', ''), _t.get('hint', ''))
    if seibun and seibun.get('why'): why.append(seibun['why'])
    if seibun and seibun.get('key'):
        import cv2
        _img = cv2.imread(a.design); _lab = cv2.imread(seibun['file'])
        _o, seibun['top'], seibun['bottom'] = _sr.place(_img, _lab)
        a.design = os.path.join(a.out, '_design_seibun.png'); cv2.imwrite(a.design, _o)
    else: seibun = None
if not a.back_logo and not a.no_back_logo and not a.back.strip():
    from shop_rules import back_logo as _bl
    a.back_logo = _bl(a.shop, json.loads(a.task).get('name', '') if a.task.strip() else '')
# 名前が正面（横506〜923px）からはみ出していたら、文字のまとまりを縮めて収める。デザイン画像そのもの（と out/design.jpg）を書き換える
fit = None
if a.fit and not a.no_fit:
    try:
        import cv2, shutil
        from fitfront import fit as _fit
        _img = cv2.imread(a.design)
        _o, fit = _fit(_img)
        if fit.get('changed'):
            cv2.imwrite(a.design, _o, [cv2.IMWRITE_JPEG_QUALITY, 95]) if a.design.lower().endswith(('.jpg', '.jpeg')) else cv2.imwrite(a.design, _o)
            _d = os.path.join(a.out, 'design.jpg')
            if os.path.abspath(_d) != os.path.abspath(a.design): cv2.imwrite(_d, _o, [cv2.IMWRITE_JPEG_QUALITY, 95])
    except Exception as e:
        fit = {'error': str(e)[:200]}

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        pg = await b.new_page(viewport={'width': 1400, 'height': 1000})
        errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
        # 裏の文字の書体（@fontsource を jsdelivr から読む）は、手元の npm パッケージから返す（クラウドから jsdelivr に出られないため）
        async def fonts(route):
            import re as _re
            from textlayer import _pkg
            m = _re.match(r'https://cdn\.jsdelivr\.net/npm/@fontsource/([^@/]+)@[^/]+/(.+)$', route.request.url)
            try:
                fp = os.path.join(_pkg(m.group(1)), m.group(2)) if m else ''
                if fp and os.path.exists(fp):
                    ct = 'text/css' if fp.endswith('.css') else 'font/woff2' if fp.endswith('.woff2') else 'font/woff'
                    return await route.fulfill(status=200, body=open(fp, 'rb').read(), headers={'Content-Type': ct, 'Access-Control-Allow-Origin': '*'})
            except Exception as e:
                errs.append('font ' + str(e))
            await route.fulfill(status=404, body='')
        await pg.route('https://cdn.jsdelivr.net/npm/@fontsource/**', fonts)
        await pg.goto('file://' + os.path.abspath(a.html)); await pg.wait_for_timeout(2500)
        await pg.set_input_files('#fileDesign', a.design); await pg.wait_for_timeout(2500)
        for n, v in spec.items():
            if n == 'tagAdj': continue
            loc = pg.locator(f'input[name="{n}"][value="{v}"]')
            if not await loc.count():
                sys.exit(f'仕様なし {n}={v}')
            await loc.first.evaluate('el => el.click()'); await pg.wait_for_timeout(500)
        for i in checks:
            await pg.evaluate("id => { const el = document.getElementById(id); if (el && !el.checked) el.click(); }", i); await pg.wait_for_timeout(300)
        if a.tag_adj.strip():
            t = json.loads(a.tag_adj)
            ok = await pg.evaluate("""t => { const k = (document.querySelector('input[name=tag]:checked') || {}).value, el = document.getElementById('tagAdj');
              if (!k || !el || el.hidden) return false;
              const set = (id, v) => { if (v === undefined) return; const e = document.getElementById(id); e.value = v; e.dispatchEvent(new Event('input')); };
              set('tx', t.x); set('ty', t.y); set('tz', t.z);
              const n = {0: 0, 270: 1, 180: 2, 90: 3}[((t.r || 0) % 360 + 360) % 360] || 0; // r：回転（90／270＝横向き）。ボタン1回で270°
              for (let i = 0; i < n; i++) document.getElementById('tagRot').click(); return true; }""", t)
            if not ok:
                sys.exit('--tag-adj：タグが選ばれていないか、位置を変えられないタグです')
            await pg.wait_for_timeout(1500)
        back = None
        if a.back.strip():
            back = await pg.evaluate("([t, o]) => window.__setBackText(t, o)", [a.back.strip(), json.loads(a.back_opt or '{}')]); await pg.wait_for_timeout(2500)
        if a.back_logo and not back:  # 店のロゴを裏に（裏の文字と同じ大きさの決まり：幅≦240px・高さ≦600px・中心585px、1440×1024換算）
            await pg.set_input_files('#fileLogo', a.back_logo); await pg.wait_for_timeout(1500)
            back = await pg.evaluate("""top => { const img = window.__logoImg && window.__logoImg(); if (!img) return null;
              const mh = top ? Math.max(120, top - 254 - 12) : 600, cy = top ? (254 + top - 12) / 2 : 585;
              const lw = Math.min(380, mh * img.width / img.height), set = (id, v) => { const e = document.getElementById(id); e.value = v; e.dispatchEvent(new Event('input')); };
              const u = document.getElementById('useLogo'); if (!u.checked) u.click();
              set('size', (lw / 1440 * 100).toFixed(1)); set('pos', (cy / 1024 * 100).toFixed(1));
              return { logo: true, size: +document.getElementById('size').value, w: img.width, h: img.height }; }""", int(seibun["top"]) if seibun else 0)
            if not back: errs.append('裏のロゴを入れられませんでした')
            else: back['file'] = os.path.basename(a.back_logo)
            await pg.wait_for_timeout(2500)
        await pg.wait_for_timeout(2000)
        if 'サンプル表示中' in await pg.inner_text('#badge'):
            sys.exit('デザインが反映されませんでした')
        res = await pg.evaluate("""async () => {
          const out = document.getElementById('out');
          const shrink = (src, max) => { const k = Math.min(1, max / Math.max(src.width, src.height)); const c = document.createElement('canvas');
            c.width = Math.round(src.width * k); c.height = Math.round(src.height * k); c.getContext('2d').drawImage(src, 0, 0, c.width, c.height); return c; };
          const url = (c, t, q) => c.toDataURL(t, q).split(',')[1];
          const tc = window.__buildTagCanvas && window.__buildTagCanvas(), tk = (document.querySelector('input[name=tag]:checked') || {}).value;
          return { submission: url(out, 'image/jpeg', 0.92), subPrev: url(shrink(out, 1100), 'image/jpeg', 0.82),
            tag: tc ? url(tc, 'image/png') : null, tagName: tc ? ((window.__TAGNAME || {})[tk] || tk) : null,
            design: document.getElementById('useLogo').checked && window.__designJpeg ? window.__designJpeg(0.95) : null };
        }""")
        bp = os.path.join(a.out, 'design_back.jpg')
        if os.path.exists(bp): os.remove(bp)
        if not back: res['design'] = None
        if seibun and not res.get('design'):  # 成分表を入れたデザイン画像も design_back.jpg に（register.py はこれを送る）
            import cv2 as _cv; _cv.imwrite(bp, _cv.imread(a.design), [_cv.IMWRITE_JPEG_QUALITY, 95])
        for k, fn in [('submission', 'submission.jpg'), ('subPrev', 'submission_preview.jpg'), ('tag', 'tag.png'), ('design', 'design_back.jpg')]:
            if res.get(k):
                open(os.path.join(a.out, fn), 'wb').write(base64.b64decode(res[k]))
        info = {'tagName': res.get('tagName'), 'back': back, 'seibun': seibun, 'fit': fit, 'errors': errs, 'spec': spec, 'checks': checks, 'specWhy': why}
        json.dump(info, open(os.path.join(a.out, 'compose.json'), 'w'), ensure_ascii=False)
        print(json.dumps(info, ensure_ascii=False))
        await b.close()

asyncio.run(main())


# タグの中身を別データ（キーホルダーのデザイン）にする（2026-12-02 ユーザー指定：ゴールド ライト／ひかる）。
# タグ用データを縦いっぱいに置いたデザインでもう一度合成し、タグの部分（右下の、2つの提出用で違うところ）だけを差し替える。
def _tag_src():
    if a.no_tag_img: return ''
    if a.tag_img: return a.tag_img
    for d in [os.path.dirname(os.path.abspath(a.design)), os.path.abspath(a.out)]:
        p = os.path.join(d, 'tag_src.jpg')
        if os.path.exists(p): return p
    return ''
_ts = _tag_src()
if _ts and spec.get('tag') not in (None, '', 'none'):
    import cv2, numpy as np, subprocess, tempfile, shutil
    tmp = tempfile.mkdtemp(prefix='tagsrc_')
    t = cv2.imread(_ts)
    k = 1024 / t.shape[0]; t = cv2.resize(t, (max(1, round(t.shape[1] * k)), 1024), interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
    if t.shape[1] > 1440: t = t[:, (t.shape[1] - 1440) // 2:(t.shape[1] - 1440) // 2 + 1440]
    B = np.full((1024, 1440, 3), 255, np.uint8); x0 = (1440 - t.shape[1]) // 2; B[:, x0:x0 + t.shape[1]] = t
    cv2.imwrite(os.path.join(tmp, 'design.jpg'), B, [cv2.IMWRITE_JPEG_QUALITY, 95])
    cmd = [sys.executable, os.path.abspath(__file__), os.path.join(tmp, 'design.jpg'), '--spec', json.dumps(spec), '--checks', json.dumps(checks), '--out', tmp, '--no-tag-img', '--no-back-logo', '--html', a.html]
    if a.tag_adj.strip(): cmd += ['--tag-adj', a.tag_adj]
    cmd += ['--seibun', seibun['key']] if seibun else ['--no-seibun']
    r = subprocess.run(cmd, capture_output=True, text=True)
    ok = False
    try:
        A_ = cv2.imread(os.path.join(a.out, 'submission.jpg')); B_ = cv2.imread(os.path.join(tmp, 'submission.jpg'))
        d = (np.abs(A_.astype(int) - B_.astype(int)).max(2) > 6).astype(np.uint8)
        H, W = d.shape; d[:int(H * 0.6)] = 0; d[:, :int(W * 0.6)] = 0
        n, lab, st, _ = cv2.connectedComponentsWithStats(cv2.morphologyEx(d, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8)))
        if n > 1:
            i = 1 + int(np.argmax(st[1:, 4])); x, y, w, h = st[i, :4]; pd = 4
            A_[y - pd:y + h + pd, x - pd:x + w + pd] = B_[y - pd:y + h + pd, x - pd:x + w + pd]
            cv2.imwrite(os.path.join(a.out, 'submission.jpg'), A_, [cv2.IMWRITE_JPEG_QUALITY, 92])
            pv = os.path.join(a.out, 'submission_preview.jpg'); ph, pw = cv2.imread(pv).shape[:2]
            cv2.imwrite(pv, cv2.resize(A_, (pw, ph), interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 82])
            if os.path.exists(os.path.join(tmp, 'tag.png')): shutil.copy(os.path.join(tmp, 'tag.png'), os.path.join(a.out, 'tag.png'))
            ok = True
    except Exception as e:
        print('タグの差し替えに失敗', e, file=sys.stderr)
    info = json.load(open(os.path.join(a.out, 'compose.json')))
    info['tagSrc'] = os.path.basename(_ts) if ok else ('失敗 ' + (r.stderr or r.stdout)[-200:])
    json.dump(info, open(os.path.join(a.out, 'compose.json'), 'w'), ensure_ascii=False)
    print(json.dumps({'tagSrc': info['tagSrc']}, ensure_ascii=False))
    shutil.rmtree(tmp, ignore_errors=True)
