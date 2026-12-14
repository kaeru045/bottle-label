// ナノバナナ（Gemini API の画像生成）の呼び出し窓口（2026-12-14 ユーザー指定「背景書き足しはナノバナナで」）。管理サイトの Apps Script に新しいファイルとして足す。
// キーはスクリプトプロパティ GEMINI_API_KEY（コードには書かない。ユーザーが自分で設定する）。合言葉の確認は元の doPost に任せる。
// 呼び方：{action:'gemini', key, model:'gemini-nano-banana-3', body:{contents:[…], generationConfig:{…}}}
var __doPostOrigG = doPost;
doPost = function (e) {
  var b;
  try { b = JSON.parse(e.postData.contents); } catch (x) { return __doPostOrigG(e); }
  if (!b || b.action !== 'gemini') return __doPostOrigG(e);
  var out = function (o) { return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON); };
  try {
    var chk = JSON.parse(__doPostOrigG({ postData: { contents: JSON.stringify({ action: '__gemini_ping__', key: b.key }) }, parameter: {} }).getContent());
    if (chk && chk.error === 'キーが違います') return out({ ok: false, error: 'キーが違います' });
  } catch (x) { return out({ ok: false, error: '合言葉の確認に失敗: ' + x }); }
  var k = PropertiesService.getScriptProperties().getProperty('GEMINI_API_KEY');
  if (!k) return out({ ok: false, error: 'GEMINI_API_KEY が未設定' });
  var model = String(b.model || 'gemini-nano-banana-3');
  if (!/^[\w.\-]+$/.test(model)) return out({ ok: false, error: 'model が不正' });
  try {
    var r = UrlFetchApp.fetch('https://generativelanguage.googleapis.com/v1beta/models/' + model + ':generateContent', {
      method: 'post', contentType: 'application/json', headers: { 'x-goog-api-key': k }, payload: JSON.stringify(b.body || {}), muteHttpExceptions: true });
    var t = r.getContentText(), j;
    try { j = JSON.parse(t); } catch (x) { j = t.slice(0, 2000); }
    return out({ ok: r.getResponseCode() < 300, status: r.getResponseCode(), body: j });
  } catch (x) {
    return out({ ok: false, error: String(x) });
  }
};
