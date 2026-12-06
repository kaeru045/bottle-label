#!/usr/bin/env python3
"""ChatGPT（OpenAI API）を管理サイト経由で呼ぶ（キーは管理サイトのスクリプトプロパティ OPENAI_API_KEY）。2026-12-06〜
管理サイトの Apps Script に tools/gas/openai.gs を足してある（action 'openai'）。

  python3 openai_api.py gen  'プロンプト' out.png [--size 1536x1024] [--quality medium]
  python3 openai_api.py edit 'プロンプト' out.png --image in.jpg [--image ref.png] [--mask mask.png]
  python3 openai_api.py text 'プロンプト'

環境変数 ORISHAN_URL / ORISHAN_KEY が要る。残高が切れたら 429 insufficient_quota（チャージはユーザーが手動で行う）。
"""
import argparse, base64, io, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import api  # noqa: E402

MODEL_IMG = os.environ.get('OPENAI_IMAGE_MODEL', 'gpt-image-2')
MODEL_TXT = os.environ.get('OPENAI_TEXT_MODEL', 'gpt-5-mini')


def call(path, body=None, files=None, fields=None, method='post', timeout=400):
    req = {'action': 'openai', 'method': method, 'path': path}
    if files:
        req['files'] = files; req['fields'] = fields or {}
    else:
        req['body'] = body or {}
    r = api(req, timeout=timeout)
    if not r.get('ok'):
        b = r.get('body') or {}
        msg = (b.get('error') or {}).get('message') if isinstance(b, dict) else str(b)
        raise RuntimeError('OpenAI エラー %s: %s' % (r.get('status'), msg or r.get('error')))
    return r['body']


def _png(path, maxside=2048):
    from PIL import Image
    im = Image.open(path)
    im = im.convert('RGBA') if im.mode in ('RGBA', 'LA', 'P') else im.convert('RGB')
    if max(im.size) > maxside:
        s = maxside / max(im.size); im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
    buf = io.BytesIO(); im.save(buf, 'PNG')
    return base64.b64encode(buf.getvalue()).decode()


def _save(body, out):
    d = body['data'][0]
    open(out, 'wb').write(base64.b64decode(d['b64_json']))
    return out


def gen(prompt, out, size='1536x1024', quality='medium'):
    return _save(call('/v1/images/generations', {'model': MODEL_IMG, 'prompt': prompt, 'size': size, 'quality': quality, 'n': 1}), out)


def edit(prompt, out, images, mask=None, size='1536x1024', quality='medium'):
    files = [{'field': 'image[]', 'name': 'image%d.png' % i, 'type': 'image/png', 'data': _png(p)} for i, p in enumerate(images)]
    if mask: files.append({'field': 'mask', 'name': 'mask.png', 'type': 'image/png', 'data': _png(mask)})
    return _save(call('/v1/images/edits', files=files, fields={'model': MODEL_IMG, 'prompt': prompt, 'size': size, 'quality': quality, 'n': 1}), out)


def text(prompt, model=None):
    b = call('/v1/responses', {'model': model or MODEL_TXT, 'input': prompt})
    return b.get('output_text') or ''.join(c.get('text', '') for o in b.get('output', []) for c in (o.get('content') or []))


def main():
    ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest='cmd', required=True)
    g = sub.add_parser('gen'); g.add_argument('prompt'); g.add_argument('out')
    e = sub.add_parser('edit'); e.add_argument('prompt'); e.add_argument('out'); e.add_argument('--image', action='append', required=True); e.add_argument('--mask')
    for p in (g, e):
        p.add_argument('--size', default='1536x1024'); p.add_argument('--quality', default='medium')
    t = sub.add_parser('text'); t.add_argument('prompt'); t.add_argument('--model')
    a = ap.parse_args()
    if a.cmd == 'gen': print(gen(a.prompt, a.out, a.size, a.quality))
    elif a.cmd == 'edit': print(edit(a.prompt, a.out, a.image, a.mask, a.size, a.quality))
    else: print(text(a.prompt, a.model))


if __name__ == '__main__':
    main()
