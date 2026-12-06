// ChatGPT（OpenAI API）の呼び出し窓口（2026-12-06）。管理サイトの Apps Script に新しいファイルとして足す。
// キーはスクリプトプロパティ OPENAI_API_KEY（コードには書かない）。合言葉の確認は元の doPost に任せる。
// 呼び方：{action:'openai', key, method:'post'|'get', path:'/v1/…', body:{…}}
//   画像ファイルを送るとき（/v1/images/edits など）は body の代わりに fields:{…}, files:[{field, name, type, data(base64)}]
var __doPostOrig = doPost;
doPost = function (e) {
  var b;
  try { b = JSON.parse(e.postData.contents); } catch (x) { return __doPostOrig(e); }
  if (!b || b.action !== 'openai') return __doPostOrig(e);
  var out = function (o) { return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON); };
  // 合言葉の確認（存在しない操作を元の処理に渡し、「キーが違います」かどうかだけ見る）
  try {
    var chk = JSON.parse(__doPostOrig({ postData: { contents: JSON.stringify({ action: '__openai_ping__', key: b.key }) }, parameter: {} }).getContent());
    if (chk && chk.error === 'キーが違います') return out({ ok: false, error: 'キーが違います' });
  } catch (x) { return out({ ok: false, error: '合言葉の確認に失敗: ' + x }); }
  var k = PropertiesService.getScriptProperties().getProperty('OPENAI_API_KEY');
  if (!k) return out({ ok: false, error: 'OPENAI_API_KEY が未設定' });
  var path = String(b.path || '');
  if (!/^\/v1\/[\w\/\-.?=&]+$/.test(path)) return out({ ok: false, error: 'path が不正' });
  var opt = { method: (b.method || 'post').toLowerCase(), headers: { Authorization: 'Bearer ' + k }, muteHttpExceptions: true };
  if (opt.method !== 'get') {
    if (b.files) {
      var p = {};
      Object.keys(b.fields || {}).forEach(function (f) { p[f] = String(b.fields[f]); });
      b.files.forEach(function (f) { p[f.field] = Utilities.newBlob(Utilities.base64Decode(f.data), f.type || 'image/png', f.name || 'image.png'); });
      opt.payload = p;
    } else {
      opt.contentType = 'application/json';
      opt.payload = JSON.stringify(b.body || {});
    }
  }
  try {
    var r = UrlFetchApp.fetch('https://api.openai.com' + path, opt);
    var t = r.getContentText(), j;
    try { j = JSON.parse(t); } catch (x) { j = t.slice(0, 2000); }
    return out({ ok: r.getResponseCode() < 300, status: r.getResponseCode(), body: j });
  } catch (x) {
    return out({ ok: false, error: String(x) });
  }
};
