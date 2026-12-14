#!/usr/bin/env python3
"""ナノバナナ（Gemini の画像生成）を管理サイト経由で呼ぶ（キーは管理サイトのスクリプトプロパティ GEMINI_API_KEY）。2026-12-14〜
管理サイトの Apps Script に tools/gas/gemini.gs を足してある（action 'gemini'）。

  python3 nb_api.py OUT.png '指示' [画像 …] [--ar 3:2]

環境変数 ORISHAN_URL / ORISHAN_KEY が要る。
"""
import argparse, base64, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import api  # noqa: E402

MODEL = os.environ.get('NB_MODEL', 'gemini-nano-banana-3')


def gen(prompt, out, images=(), ar='3:2', size='2K', timeout=400):
    parts = [{'text': prompt}]
    for f in images:
        parts.append({'inline_data': {'mime_type': 'image/png' if f.lower().endswith('png') else 'image/jpeg',
                                      'data': base64.b64encode(open(f, 'rb').read()).decode()}})
    body = {'contents': [{'parts': parts}],
            'generationConfig': {'responseModalities': ['IMAGE', 'TEXT'], 'imageConfig': {'aspectRatio': ar, 'imageSize': size}}}
    r = api({'action': 'gemini', 'model': MODEL, 'body': body}, timeout=timeout)
    if not r.get('ok'):
        b = r.get('body') or {}
        msg = (b.get('error') or {}).get('message') if isinstance(b, dict) else str(b)
        raise RuntimeError('ナノバナナ エラー %s: %s' % (r.get('status'), msg or r.get('error')))
    for c in r['body'].get('candidates', []):
        for p in c.get('content', {}).get('parts', []):
            x = p.get('inlineData') or p.get('inline_data')
            if x:
                open(out, 'wb').write(base64.b64decode(x['data'])); return out
    raise RuntimeError('ナノバナナが画像を返しませんでした')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('out'); ap.add_argument('prompt'); ap.add_argument('images', nargs='*'); ap.add_argument('--ar', default='3:2')
    a = ap.parse_args(); print(gen(a.prompt, a.out, a.images, a.ar))
