// テンプレPSDの自動取り出し（2026-12-07）。管理サイトの Apps Script に新しいファイル tplcopy として足す。
// 「現行のテンプレ(E-⚪︎⚪︎⚪︎)」から指定の E-番号の PSD を、マイドライブの「テンプレPSD（自動）」にコピーする。
// Mac mini の Google ドライブが同期するので、保存ボタンなしで Mac mini から読める。テンプレが新しくなっていたらコピーし直す。
// 呼び方：{action:'tplCopy', key, name:'E-256'}
var __doPostTpl = doPost;
doPost = function (e) {
  var b;
  try { b = JSON.parse(e.postData.contents); } catch (x) { return __doPostTpl(e); }
  if (!b || b.action !== 'tplCopy') return __doPostTpl(e);
  var out = function (o) { return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON); };
  try {
    var chk = JSON.parse(__doPostTpl({ postData: { contents: JSON.stringify({ action: '__tpl_ping__', key: b.key }) }, parameter: {} }).getContent());
    if (chk && chk.error === 'キーが違います') return out({ ok: false, error: 'キーが違います' });
  } catch (x) { return out({ ok: false, error: '合言葉の確認に失敗: ' + x }); }
  try {
    var SRC = '1sMDr-5phbLWS2uevIeAUyqPA7cdZESWC';
    var name = String(b.name || '').replace(/\s/g, '').toUpperCase().replace(/^E(\d)/, 'E-$1');
    if (!/^E-\d+$/.test(name)) return out({ ok: false, error: 'E-番号が不正: ' + b.name });
    var it = DriveApp.getFolderById(SRC).getFilesByName(name + '.psd');
    if (!it.hasNext()) return out({ ok: false, error: name + '.psd がテンプレのフォルダにありません' });
    var src = it.next();
    var root = DriveApp.getRootFolder(), dn = 'テンプレPSD（自動）';
    var fi = root.getFoldersByName(dn), dst = fi.hasNext() ? fi.next() : root.createFolder(dn);
    var ex = dst.getFilesByName(name + '.psd'), cur = ex.hasNext() ? ex.next() : null;
    if (cur && cur.getDateCreated() >= src.getLastUpdated() && cur.getSize() === src.getSize())
      return out({ ok: true, name: name, id: cur.getId(), copied: false, size: cur.getSize() });
    if (cur) cur.setTrashed(true);
    var cp = src.makeCopy(name + '.psd', dst);
    return out({ ok: true, name: name, id: cp.getId(), copied: true, size: cp.getSize() });
  } catch (x) {
    return out({ ok: false, error: String(x) });
  }
};
