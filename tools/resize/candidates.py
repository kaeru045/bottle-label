#!/usr/bin/env python3
"""リサイズ候補の登録・取得・状態変更（管理サイトの「リサイズ候補」）。

  python3 candidates.py known                     … 登録済みの候補ID一覧
  python3 candidates.py add ITEMS.json            … 候補を登録（Asanaの添付写真をダウンロードしてサムネと一緒に送る）。全自動：登録と同時に「リサイズ依頼」にする
      ITEMS.json: [{"id":"<タスクgid>-<添付gid>","order","shop","name","due","asana","notes","spec":{...},"text":"<文字入れの文言（任意）>","photo_url","photo_name","task":{"name":タスク名,"field":仕様欄,"notes":説明},"tag_url":"<タグ（キーホルダー）用の別データのURL（任意）>"}, ...]（task があれば spec_rules.py でリボン・デコ・タグなどを足す）
      添付は JPG・PNG のほか PSD（フォトショップ）も読める（合成した見た目で使う。2026-12-02）。tag_url があればタグの中身はそのデータ（src・fixsrc が DIR/tag_src.jpg に保存し、compose.py が自動で使う）
  python3 candidates.py queue                     … 「リサイズする」が押された候補（状態「文字案決定」＝文字案が選ばれたものも）
  python3 candidates.py chosen ID OUTPATH         … 選ばれた文字案のデザイン画像
  python3 candidates.py src ID OUTPATH            … 候補の元画像をダウンロード
  python3 candidates.py state ID 状態 [エラー文]   … 状態を変える（作成中・エラー など）
"""
import re, io, json, os, sys
import cv2, numpy as np, requests
from common import api, verify


def enc(img, max_side, q, name):
    h, w = img.shape[:2]; k = min(1, max_side / max(h, w))
    if k < 1: img = cv2.resize(img, (round(w * k), round(h * k)), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode('.jpg', img, [cv2.IMWRITE_JPEG_QUALITY, q])
    import base64
    return {'name': name, 'data': base64.b64encode(buf.tobytes()).decode()}


def psd_decode(data):
    """PSD（フォトショップ）を合成した画像にする（2026-12-02 ユーザー指定：PSDだけ添付の依頼が作られずに残っていた件）"""
    try:
        from psd_tools import PSDImage
    except ImportError:
        import subprocess
        subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', '--break-system-packages', 'psd-tools'], check=True)
        from psd_tools import PSDImage
    p = PSDImage.open(io.BytesIO(data))
    im = (p.composite() or p.topil()).convert('RGBA')
    return cv2.cvtColor(np.array(im), cv2.COLOR_RGBA2BGRA)


def decode(data):
    if data[:4] == b'8BPS': return psd_decode(data)
    return cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_UNCHANGED)


def load_url(url):
    r = requests.get(url, timeout=300, verify=verify()); r.raise_for_status()
    im = decode(r.content)
    if im is None: raise RuntimeError('画像として読めません')
    if im.ndim == 2: im = cv2.cvtColor(im, cv2.COLOR_GRAY2BGR)
    if im.shape[2] == 4:  # 透過は白で埋める
        al = im[:, :, 3:4].astype(np.float32) / 255
        im = (im[:, :, :3].astype(np.float32) * al + 255 * (1 - al)).astype(np.uint8)
    return im


def save_tag(spec_json, outpath):
    """候補の仕様に tagImg（タグ用の別データ）があれば、元画像と同じフォルダに tag_src.jpg として保存（compose.py が自動で使う）"""
    try: sp = json.loads(spec_json or '{}') if isinstance(spec_json, str) else (spec_json or {})
    except Exception: return None
    t = sp.get('tagImg') if isinstance(sp, dict) else None
    if not t: return None
    import base64
    p = os.path.join(os.path.dirname(os.path.abspath(outpath)), 'tag_src.jpg')
    open(p, 'wb').write(base64.b64decode(t.split(',', 1)[1])); return p


def short(o):
    """表示用：tagImg の中身は長いので省く"""
    if isinstance(o, dict): return {k: ('あり（src・fixsrc で tag_src.jpg に保存）' if k == 'tagImg' else short(v)) for k, v in o.items()}
    if isinstance(o, list): return [short(x) for x in o]
    if isinstance(o, str) and '"tagImg"' in o:
        try: return json.dumps(short(json.loads(o)), ensure_ascii=False)
        except Exception: return o
    return o


cmd = sys.argv[1] if len(sys.argv) > 1 else ''
if cmd == 'known':
    print(json.dumps(api({'action': 'resizeKnown'}), ensure_ascii=False))
elif cmd == 'add':
    items = json.load(open(sys.argv[2])); known = set(api({'action': 'resizeKnown'}).get('ids', []))
    added = 0
    for it in items:
        if it['id'] in known: continue
        try:
            if it.get('task'):  # 2026-11-13：リボン・デコ・タグなどのオプションを Asana の文面から足す（spec_rules.py）
                from spec_rules import derive
                t = it.pop('task'); sp = it.get('spec') or {}
                base, ch = (sp.get('spec', {}), sp.get('checks', [])) if 'spec' in sp else (sp, it.get('checks', []))
                hint = '|'.join(x for x in [str(it.get('id', '')).split('-')[-1], it.get('name', ''), t.get('hint', '')] if x)  # 2026-12-01：タグの形が複数の依頼は、この案件の段落の形
                base, ch, _ = derive(t.get('name', ''), t.get('field', ''), t.get('notes', ''), base, ch, hint)
                it['spec'] = {'spec': base, 'checks': ch}
            if it.get('tag_url'):  # タグ（キーホルダー）用の別データ：タグの中身に使う（2026-12-02）。仕様の tagImg に小さいJPEGで入れる
                ti = load_url(it.pop('tag_url')); it.pop('tag_name', None)
                k = min(1, 520 / max(ti.shape[:2])); ti = cv2.resize(ti, (round(ti.shape[1] * k), round(ti.shape[0] * k)), interpolation=cv2.INTER_AREA)
                import base64
                sp = it.get('spec') or {}
                if 'spec' not in sp: sp = {'spec': sp, 'checks': it.get('checks', [])}
                sp['tagImg'] = 'data:image/jpeg;base64,' + base64.b64encode(cv2.imencode('.jpg', ti, [cv2.IMWRITE_JPEG_QUALITY, 88])[1].tobytes()).decode()
                it['spec'] = sp
                it['notes'] = '【タグの中身は別データ（キーホルダー）】\n' + str(it.get('notes') or '')
            im = load_url(it.pop('photo_url')); stem = os.path.splitext(it.pop('photo_name', 'photo'))[0]
            from ready import check
            ok, why = check(im.shape[1], im.shape[0])
            if ok: it['notes'] = '【リサイズ不要：' + why + '】そのまま提出用を自動で作ります\n' + str(it.get('notes') or '')
            it['photo'] = enc(im, 4000, 92, f'リサイズ元_{stem}.jpg'); it['thumb'] = enc(im, 700, 80, f'リサイズ元_{stem}_小.jpg')
            r = api({'action': 'resizeAdd', 'items': [it]}); added += r.get('added', 0)
            if r.get('added'):  # 全自動：拾った候補はすぐ「リサイズ依頼」にして、同じ定期実行で作る（画面で選ばなくてよい）
                api({'action': 'resizeState', 'id': it['id'], 'state': 'リサイズ依頼'}); r['auto'] = 'リサイズ不要→そのまま作成' if ok else '自動でリサイズ'
            print(it['id'], r)
        except Exception as e:
            print(it['id'], 'エラー', e)
    print(json.dumps({'added': added}))
elif cmd == 'fill':  # 手動の依頼（AsanaのURLだけ）に、Asanaの添付写真と仕様などを入れる
    # python3 candidates.py fill ID PHOTO_URL PHOTO_NAME ['{"spec":{...},"checks":[...]}'] ['{"店名":..,"名前":..,"期日":..,"注文":..}']
    im = load_url(sys.argv[3]); stem = os.path.splitext(sys.argv[4])[0]
    body = {'action': 'resizeUpdate', 'id': sys.argv[2], 'photo': enc(im, 4000, 92, f'リサイズ元_{stem}.jpg'), 'thumb': enc(im, 700, 80, f'リサイズ元_{stem}_小.jpg')}
    if len(sys.argv) > 5 and sys.argv[5]: body['spec'] = json.loads(sys.argv[5])
    if len(sys.argv) > 6 and sys.argv[6]: body.update(json.loads(sys.argv[6]))
    print(json.dumps(api(body), ensure_ascii=False))
elif cmd == 'fixes':  # リサイズ案件の修正依頼（管理サイトの「🔧 修正を依頼」）
    print(json.dumps(api({'action': 'fixes', 'resize': True}), ensure_ascii=False))
elif cmd == 'fixsrc':  # python3 candidates.py fixsrc 一覧のID OUTPATH … その案件を作った元画像と候補の情報
    c = api({'action': 'resizeFindByResult', 'result': sys.argv[2]})
    if not c.get('ok'): sys.exit(json.dumps(c, ensure_ascii=False))
    r = api({'action': 'resizeSrc', 'id': c['item']['ID']})
    if not r.get('ok'): sys.exit(json.dumps(r, ensure_ascii=False))
    import base64
    open(sys.argv[3], 'wb').write(base64.b64decode(r['data']))
    it = c['item']; st = ''
    try: st = json.loads(it.get('文字案') or '[]')[int(it.get('文字選択'))]['style']
    except Exception: pass
    tg = save_tag(it.get('仕様'), sys.argv[3])
    # 2026-12-10 ユーザー指定：修正の前に必ずAsanaを読み直す（写真が差し替わっていることがある）。どの添付から作ったかを返す
    ids = str(it['ID']).split('-'); gid = ids[0] if ids and ids[0].isdigit() else ''
    gid = gid or (re.search(r'(\d{10,})\D*$', str(it.get('Asana') or '')) or [None, ''])[1]
    print(json.dumps({'cand': it['ID'], 'src': sys.argv[3], 'tag_src': tg or '', '説明': it.get('説明', ''), '文字': it.get('文字', ''), '文字の飾り': st, '大きさ': it.get('大きさ', '') or '標準',
                      'asana_gid': gid, '元の添付gid': ids[1] if len(ids) > 1 and ids[1].isdigit() else '', '元の添付名': it.get('添付名', '') or it.get('元画像名', ''),
                      '注意': '作り直す前にAsana（asana_gid）を get_task・get_attachments で読み直す。写真が差し替わっていたら fill で新しい写真に替えてから fixsrc をやり直す。文字・仕様・タグの指定が変わっていればそれも反映する'}, ensure_ascii=False))
elif cmd == 'fixstate':  # python3 candidates.py fixstate 一覧のID 状態（生成中|… / エラー:理由）
    print(json.dumps(api({'action': 'fixState', 'id': sys.argv[2], 'state': sys.argv[3]}), ensure_ascii=False))
elif cmd == 'chosen':  # python3 candidates.py chosen ID OUTPATH … 画面で選ばれた文字案のデザイン画像（2880×2048）
    r = api({'action': 'resizeTextChosen', 'id': sys.argv[2]})
    if not r.get('ok'): sys.exit(json.dumps(r, ensure_ascii=False))
    import base64
    open(sys.argv[3], 'wb').write(base64.b64decode(r['data']))
    print(json.dumps({k: v for k, v in r.items() if k != 'data'}, ensure_ascii=False))
elif cmd == 'queue':
    print(json.dumps(short(api({'action': 'resizeQueue'})), ensure_ascii=False))
elif cmd == 'src':
    r = api({'action': 'resizeSrc', 'id': sys.argv[2]})
    if not r.get('ok'): sys.exit(json.dumps(r, ensure_ascii=False))
    import base64
    open(sys.argv[3], 'wb').write(base64.b64decode(r['data']))
    tg = None
    try:
        c = next((x for x in api({'action': 'resizeQueue'}).get('items', []) if x.get('ID') == sys.argv[2]), None)
        if c: tg = save_tag(c.get('仕様'), sys.argv[3])
    except Exception: pass
    print(sys.argv[3], r.get('name'), ('タグ用データ→ ' + tg) if tg else '')
elif cmd == 'state':
    print(json.dumps(api({'action': 'resizeState', 'id': sys.argv[2], 'state': sys.argv[3], 'error': sys.argv[4] if len(sys.argv) > 4 else ''}), ensure_ascii=False))
else:
    sys.exit(__doc__)
