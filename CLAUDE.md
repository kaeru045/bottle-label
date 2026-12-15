# CLAUDE.md — ボトルラベル提出フォーマット

ユーザー向けの説明・依頼履歴は README.md。ここは開発メモ。

## 構成
- `src/index.html` が本体（1ファイル、素材は `src/assets/` を相対パスで読む）。編集はここだけ。
- `index.html`（ルート）は `python3 tools/build.py` で生成する公開用。素材を data URI、jsPDF/JSZip を `tools/vendor/` から埋め込み、保存は `<a download>` に差し替える。直接編集しない。
- 公開：GitHub Pages（main / root）→ https://kaeru045.github.io/bottle-label/ 。push 後数分で反映、CDN キャッシュで最大10分古い版が出る。
- 同じ `src/index.html` は claude.ai の Artifact（保存は `downloads` capability）としても公開している。Artifact では外部 fetch 不可・`<a download>` 不可なので、保存は `window.claude.use('downloads')`。
- 画面の `<span class="ver">ver …</span>` を更新のたびに書き換える（ユーザーが最新版か確認するため）。

## 合成のしくみ（compose）
- 出力は A4・300dpi（2481×3508px）。座標系は PDF pt（595.276×841.89）→ px は `S = 300/72`。
- `base.jpg`：背景＋説明文だけを描いた下地（デザイン部分は黒で描画）。
- `map.png`：R = デザインの透過量 T（白で描画−黒で描画）、G = どの配置か（1〜4：ボトル3か所＋デザイン枠、5：ボトル型タグ、6：スクエア、7：ハート型、8：猫、9：月、10：くま）。
- 各画素：`出力 = 下地 + T × デザイン色(u,v)`。(u,v) は `PLACE[i] = [a,b,c,d,e,f]`（画像の単位正方形 → PDF 座標のアフィン、Do 演算子の cm と同じ）の逆変換で求める。乗算レイヤー（GS11 Multiply）はこの式で再現できることを確認済み。
- 猫・くま・月のタグはユーザー提供の PNG（中のデザインは使わない）の透過部分だけを形として使い、ハート型と同じ大きさの枠に収めて `tag-cat/bear/moon` を作った。
- タグは `tag-<k>.png`（下地パッチ）と `tag-<k>-t.png`（T と G）で map を部分的に差し替える。位置調整は `TAGRECT` を基準に `PLACE` を作り直す（大きさ 50% = 枠をちょうど覆う）。枠外は白。
- タグの文字切り出し（makeCut）：範囲のふちで多い色を背景色とし、ふちから色の近い画素をたどって透明に（すき間も消すオプション）。タップした色も背景に追加。`tagDesign` は元の文字部分を周りの色で埋めたデザインで、合成ループで G>4（タグ）のときだけ使う。文字は drawTagText でタグの PLACE と同じ変換＋ユーザー調整で描き、タグの形で切り抜く。
- 上に重なる部品は `ov-*.png`（透過PNG、`OVL` に左上座標）：ネック色 `nk_*`、ネックシール `sl_lx_*`／`sl_cl_*`、デコ、リボン、タグシール、`nashi`（タグなし）、`note`（旧ネック説明・現在非表示）。
- ネック色の追加色は `nk_white` に乗算で着色、リボンの色違いは水色リボンの明度を保って色を置き換え（`recolorRibbon`）。

## 素材の取り出し（tools/extract/、参考用・パスは作業時のまま）
- 元データ：`a_提出用フォーマット.ai`（サブレイヤーを全部表示して保存し直したもの。リポジトリには入れていない・約145MB）。
- .ai の PDF 互換部分を pikepdf で読み、コンテンツストリームを `BDC /OC /MCn` ごとのレイヤー、さらに `q…Q` のグループに分割。
- 不要な描画演算子を `n` に置き換えて部品ごとに pypdfium2 でレンダリング（デザイン画像を黒・白・UV グラデーションに差し替えて3回描き、T と (u,v) を逆算）。
- 非表示のサブレイヤーは PDF 互換部分に入らないので、Illustrator 側で全部表示して保存し直してもらう必要がある。

## ユーザーの好み・決めごと
- 返答は日本語、短く。名称はユーザー指定を優先（スクエア、ハート型、ネック、Pピンク、SPL青、Pパープル、ロゴを裏に入れる など）。
- 保存名：`<名前>提出用.jpg/pdf`、`<名前>様デザイン画像.jpg`（デザイン画像は名前の後に必ず「様」、2026-11-23 ユーザー指定：register.py・admin_sync.py・check.js registerToSite・提出用ツールの保存）、`<名前>タグ_<種類>.png`。
- 手動リサイズは開発中：`#resizeDev` ブロック、URL に `#dev` を付けたときだけ表示。公開側は ChatGPT プロンプトの案内文のみ。
- タグの文字切り出し（`#cutFeature`）も開発中扱いで、`#dev` のときだけ表示。
- 横長リサイズ（`#wideDev` → `#wideModal`）も開発中扱いで、`#dev` のときだけ表示。帯の数値（上下254/917px・左右134/1306px）はユーザーが「必ず守る」と指定したフォーマット。頭は上端270px・高さ360pxに置く（自動リサイズ tools/resize は標準605px＝さらに1.4倍、文字も1.4倍。ユーザー指定 2026-10-29）。背景の描き足しは Photoshop のみ（ユーザー指定、ChatGPT 用のプロンプト・白余白の書き出しは削除済み）。生成した画像の位置合わせは、写真の内側の明るさ（平均を引いた差）が最小になる拡大・位置を 1/8→1/4→1/2 の解像度で探す。貼り付けは既存の `pick`／`pasteTargets` を使い、開いたら貼り付け先を写真（読み込み後は生成画像）に切り替える。
- 横長リサイズの自動背景拡張：`worker/firefly-proxy.js`（Cloudflare Worker）が Firefly API（IMS client_credentials → `/v2/storage/image` → `/v3/images/expand-async`、`placement.inset` で位置指定 → statusUrl をポーリング）を呼ぶ。シークレット `FIREFLY_CLIENT_ID`／`FIREFLY_CLIENT_SECRET`／`TOOL_PASS`。無料プランの外部通信50回/リクエストに収めるため、ポーリングは2秒×最大40回。ツール側の URL・合言葉は localStorage（`wideApi`／`widePass`）。Artifact 版は外部 fetch 不可なので自動は GitHub Pages 版のみ。
- 裏の文字（Asanaの「裏：〇〇」）は `await window.__setBackText(text, {dir, font, color1, color2, stroke})` でロゴ位置に入れる（向きは縦書き v／横書き h／90° r／auto、書体は `BACKFONTS`＝jsdelivr の @fontsource、色は省くとデザインから自動）。大きさは自動でフォーマット内（幅≦240px・高さ≦600px・中心585px、1440×1024換算）。`window.__designJpeg()` で文字入りのデザイン画像。画面はステップ2「裏の文字」。2026-10-29 ユーザー指定（色・書体はデザインに合わせる、縦書きに限らない）。
- 公開ページにお客様のロゴ等のサンプルを入れない。
- 宝石箱など店のロゴ（tools/deco/check.js addLogo）：logoPos が無ければ入れる前に PP-OCRv3 の文字検出（tools/deco/models/text_det.onnx、onnxruntime-web 1.19.2）で名前を探し、下中央のロゴが重なるなら名前のすぐ下へ（下端0.965まで、最小60%）。入らなければメモに警告。ロゴは幅19.4%（以前15.4%）、下が明るければ濃いガンメタル＋白い縁・暗ければ銀（2026-11-07 ユーザー指定：大きく・見えるように色変え）。
- HP（管理画面）の完全オリジナルでリサイズを作るときは、「顧客の要望」に tools/deco/hp_prompt.py の文面を毎回入れる（フォーマット・正面から文字が見える・飾りを足さない・人物はそのまま。2026-11-08 ユーザー指定）。作業はテスト注文 #04738（取り込み対象外）で行う。2026-11-10〜 生成は書き込みAPI（tools/deco/hp_api.py、管理サイトの adminWrite／adminUpload 経由、トークンはスクリプトプロパティ ADMIN_WRITE_TOKEN のみ）で行い、Chrome のスタッフログインでの生成はしない（開発の方の依頼）。生成は一度に1件、generated／failed を確かめてから次。提案・確定は押さない。
- 完成画像のチェック（tools/resize/check.py）：LINEで送る前に元画像との違い・顔の描き直し・生成部分を判定し、チェック画像と文を管理サイトに保存（2026-11-07 ユーザー指定）。
- ネックシールの「自動」（`sl_lx_auto`、既定）：デザイン全体の平均の明るさが0.5以上ならホワイト、未満ならブラック（`sealAuto()`／`window.__sealAuto()`）。依頼に色の指定が無い・おまかせのときは自動処理もこれを使う。2026-11-01 ユーザー指定（薄い色のデザインは白、濃い色のデザインは黒）。
- 裏の文字の効果（backOpt.effect：shadow／glow／emboss／3d、「+」で重ねる）と高級感の書体（shippori・oldmincho・kaisei・cormorant・bodoni・cinzelr・allura・parisienne・italiana・marcellus）を追加。2026-11-02 ユーザー指定（高級感のある文字・シャドーなどの効果）。
- Decolinoの新規生成（tools/deco/check.js makeProject）は、要望の最後に毎回「名前・必ず入れる文字を1つも見落とさず全部入れる」「依頼に無い人物・写真・イラストなど装飾やデザイン以外の画像を付け足さない」を足す（2026-11-11 ユーザー指定）。スキル orishan-auto-resize・orishan-design-fix にも同じ2点。
- 修正指示の作り直し（check.js startFix／finishFix）は本番の管理画面（admin.reserve-viva-decolino.com/ai/<注文>/generate）の案件にも対応：中身は確定案 adm-<候補id> の content（無ければ名前の「（N）」）を `?content=` で開き、「追加の要望・フィードバック」＋「再生成する（1案）」、新しい案は /api/ai-generations で待って adm-<候補id> で登録。確定済み・「文章の指示は反映されません」（写真の人物そのままのテンプレ）は押さずに知らせる（2026-11-12 ユーザー指定、#04749 は触らない）。
- チャットで頼まれたデザインの修正（2026-11-12 ユーザー指定）：その場ですぐ直し（即時修正。自動処理の修正依頼 fixreq には回さない）、修正案はチャットにだけ送る。管理サイトへの登録（register.py）とLINEへの送付はしない。ユーザーが「決定」と言った案だけを管理サイトに新しい版として登録する（登録するとLINEに流れる）。LINEグループからの修正は今までどおり（自動処理が作り直して登録・LINE送付）。
- 修正指示の作り直し（check.js startFix／startFixAdmin）は、これまでの修正指示（サイトのメモの【vN 修正】修正指示「…」）を古い順にまとめて今回の指示と一緒に渡す（`fixText(it)`、fixes に memo を追加）。再生成は毎回テンプレと写真から作り直すため、最新の指示だけだと前の修正が元に戻る（2026-11-12 ユーザー指定、横浜エゴイストで club EGOIST が消えた件）。
- LINEグループで通知の画像を引用して「OK」（または「OK <ID>」）→ 管理サイトを完了にする（GAS lineDone_、2026-11-12 ユーザー指定）。
- LINEグループで「〇〇の案件を作って」「作って 〇〇」→ 作成依頼（GAS lineMakeReq_、スクリプトプロパティ MAKE_Q、API makeReqs／makeReqSet）。毎時2・17・32・47分の定期実行がAsanaで探して作る（候補が複数なら LINE に番号一覧、「2番」「作成 2」で選ぶ）。LINEで頼まれたものは🖐️・A〜E以外・期日切れでも作る（2026-11-12 ユーザー指定）。
- おまかせ（テンプレ番号もリサイズ指定も無い依頼）も自動で作る（2026-11-13 ユーザー指定）：tools/deco/omakase.py make が HP の完全オリジナル（テスト注文#04738、書き込みAPI、bg=omakase）で生成 → compose → register（テンプレ欄「おまかせ」、元画像ID hp-<候補id>）。修正は fixes omakase:true を omakase.py fix が今の候補をもとに refine。定期実行「オリシャン おまかせの自動作成」（毎時12分）。テンプレ番号は M・P なども拾ったままでよい（同日ユーザー指定）。ネック塗装はボトルの塗装ではないのでデザインを作る。除外はボトル本体の塗装だけの依頼（同日ユーザー指定）。完成デザインの入稿（テンプレ・リサイズ指定なし）はリサイズ候補に回す（クラウンベルの件）。おまかせの背景は華やかに作り込む（光・花・フレーム・質感などの飾りは可、無地にしない。「シンプル」指定でも控えめに洗練。hp_prompt build bg=omakase、2026-11-13 ダイヤモンド カエデが単純すぎた件）。チャットの修正案は omakase.py make --no-register。
- 作れなかった・修正できなかった理由は、そのたびにLINEグループへ送る（2026-11-13 ユーザー指定）：GAS lineSay_（同じ内容は6時間に1回）。fixState エラー・resizeState エラーは管理サイトが自動で送る。Decolinoの新規作成は check.js（makeProject の失敗・waitResult で3回失敗/写真が読めない/クレジット切れ・管理画面の修正を押せないとき）、おまかせは omakase.py が action failNote で送る。
- 提出用のオプション（タグ・ネックシール・リボン🎀・デコ・ネック色・タグシール）は tools/resize/spec_rules.py が Asana のタスク名・仕様欄・説明から決める（2026-11-13 ユーザー指定：リボン・デコが反映されないことが多かった）。compose.py --task、candidates.py の item.task、omakase.py --task で自動適用、ブラウザの registerToSite には spec_rules.py の出力を渡す。🎀＝リボン（色の指定なしは水色 orig）、デコ→decoChira。
- check.js は Decolino 側に組み込み済み（2026-11-17、開発の方がログイン後の全ページで読み込み、__W・__K もサーバー側で設定）。定期実行は外部から読み込まず `typeof makeProject/checkUpdates` で確かめるだけ。check.js を直したらファイルをユーザーに送り、開発の方が確認して差し替える。
- 文字は正面（横506〜923px、1440換算）に収める（2026-11-18 ユーザー指定：毎回はみ出ていた）：check.js の FRONT_RULE を新規作成（makeProject）と修正の作り直し（fixText）の要望に毎回足す。hp_prompt も 520〜920px。LINE前のチェック（check.py）が tools/resize/fronttext.py（PP-OCR の文字検出）ではみ出し・帯かかりを「⚠️」で知らせる。
- 終わった案件の削除（定期実行「✔️・完了の案件を管理画面から消す」毎時27分）：Asanaのタスク名に✔️が付いた依頼（asanaDone）と、ステータス「完了」（LINEの「OK」など）の案件を、2日待たずに管理サイトから消す（ui removeItem）。2026-11-18 ユーザー指定。
- 名前は必ず正面に収める（2026-11-19 ユーザー指定「今後必ず」）：tools/resize/fitfront.py が名前の行（正面にかかるいちばん幅の広い行＋上下の Birthday など）と金・白の飾りを縮めて横545〜885px・中心715pxに置き、元の場所は周りの色で埋める。compose.py は既定でこれを通す（--no-fit で止める）。Decolino など compose.py を通らない登録は、check.py（毎時11・41分、register.py の直後）がはみ出しを見つけたら refit で直して新しい版として登録し直す（NO_REFIT で繰り返し防止）。
- Asanaの「デザイン」欄を作成済みにするのは、①その依頼のデザインがAsanaの説明に書かれた数だけすべて作られ、②全部LINEでOK（ステータス完了）になったときだけ（2026-11-26 ユーザー指定。定期実行「✔️・完了の案件を消す／全部OKで作成済みに」毎時27分の③）。完了の行は依頼がそろうまで消さない（そろわなくても完了から3日で消す）。11/21〜23に1つ目だけで作成済みになり2つ目が作られなかった件（宇都宮リッチ・エイジレス）の対策。
- 2026-11-22 ユーザー指定：文字だけでなく文字の枠（プレート・左右の飾り）も正面（506〜923px）に収める。人物の頭のてっぺんは270px以上下。人物のまわりにも飾りを入れる。check.js FRONT_RULE・hp_prompt に追記。fitfront.py（文字だけ縮める）は枠が崩れ汚れが残るので既定で使わない（compose.py --fit のときだけ、check.py の自動 refit も REFIT=1 のときだけ）。はみ出したら「デザイン全体を縮めて Adobe 生成拡張で周りを広げる」（スキル orishan-front-fit）。
- 顔のチェックは毎回（2026-11-22 ユーザー指定「顔が変わってないか毎回チェックして」、キャンディ黒崎で顔が描き直されていた件）：check.py の顔判定は顔のまわりで位置（ECC）と色を合わせ直してから SSIM（そのまま≧0.87・描き直し<0.84、黒崎0.81／そのままの顔0.89〜0.95）。「描き直し」なら tools/resize/facefix.py が元画像の頭（顔の楕円∩rembg の人物）を貼り戻し、compose → register で新しい版として自動登録（NO_FACEFIX で繰り返し防止）。チャットで作る修正案も送る前に `python3 check.py one 元画像 完成画像 DIR` で顔を確かめ、描き直しなら facefix.py で直してから送る。
- 店のロゴを裏に必ず入れる（2026-11-23 ユーザー指定「ミルドラは必ず裏にロゴ入れる仕様にして」）：表は tools/resize/shop_rules.py の BACK_LOGO（ミルドラ／MILDROUS → tools/resize/logos/mildrous.png）。compose.py は --shop・--task（タスク名）から自動で裏（ロゴの位置、幅≦380px（裏の帯268pxより少し大きく、2026-11-23「ロゴはもっと大きく」を2回）・高さ≦600px・中心585px）に入れ、design_back.jpg（左右端にロゴ入りのデザイン画像）も書く（--back-logo で指定、--no-back-logo で止める。裏の文字 --back があるときは文字を優先）。ブラウザの registerToSite（check.js）も SHOP_BACK_LOGO で同じ。提出用ツールに window.__logoImg を追加。スキル orishan-shop-back-logo。
- リサイズで作った依頼も、登録したら Asana の担当を Decolino にする（2026-11-24 ユーザー指定。定期実行「リサイズ候補の自動作成」B-7.5）。
- タグの形の判定（tools/resize/spec_rules.py、2026-12-01 ユーザー指定「ハートタグとボトルタグのミスが多い」）：「ボトルタグ」「アクリルタグ：ボトル」「🍾タグ」もボトル型（以前は「ボトル型」だけ）。ハートは「ハートタグ」「アクリルタグ：ハート」「タグの形→ハート」などタグとして書かれたときだけ（店名の♡で誤判定していた）。「月タグ⇨猫タグへ修正」は後の方。形が複数の依頼は、その案件の段落（添付のasset_id・名前を hint で渡す、candidates.py は自動）の形を使い、決められないときは why に⚠️。
- 管理サイト（orishan/index.html）の削除はすぐ画面から消す（2026-12-02 ユーザー指定「✔️ボックスの削除が遅すぎる」）：まとめて削除・1件ずつの「🗑 削除」とも `window.__delNow(list)` が一覧からすぐ外し、実際の removeItem は裏で3件ずつ進める（左下に「裏で削除中… 残りN件」）。残りは localStorage `orishan_delq` に覚え、閉じても次に開いたとき続きから消す。裏で削除中のIDは list の結果からも除く（`__delF`）。3回失敗したものは一覧を取り直して戻し、トーストで知らせる。
- 管理サイトのまとめて削除（2026-12-02 ユーザー指定「すぐに削除はできない？」）：Apps Script（thkleeartswin@gmail.com の「無題のプロジェクト」＝管理サイト）に `removeItems(ids)`（行を先にまとめて消し、画像は `trashFiles_` が Drive API を UrlFetchApp.fetchAll で並列にゴミ箱へ。失敗分は1枚ずつ）を追加し、ui の関数表にも入れた。画面（orishan/index.html）は 30件ずつ removeItems を呼び、`unknown fn`（未デプロイ）や失敗のときは removeItem に戻る。Apps Script は保存後に「デプロイを管理 → 新バージョン → デプロイ」をしないと反映されない（デプロイのボタンはユーザーが押す）。
- PSDだけ添付の依頼（2026-12-02 ユーザー指定、ゴールド ライト／ひかるが作られずDecolinoにも振られなかった件）：candidates.py の load_url が PSD（8BPS）も psd-tools で合成して読む。ラッピング（完成デザイン）＋キーホルダー（タグ用）が別ファイルのときは、候補に tag_url（キーホルダー）を付ける→仕様の tagImg に小さいJPEGで保存→ src・fixsrc が DIR/tag_src.jpg に書き出し→ compose.py が自動でタグの中身をそのデータに差し替える（タグ用データを縦いっぱいに置いたデザインでもう一度合成し、右下のタグ部分だけ入れ替え。--tag-img で指定、--no-tag-img で止める）。おまかせ・リサイズ候補の定期実行は、PSDも画像として扱い完成デザインの入稿として候補に回す。
- ChatGPT（OpenAI API）の組み込み（2026-12-06 ユーザー指定・従量課金、上限あり・チャージは自分で確認して手動、自動チャージなし）：管理サイトの Apps Script に tools/gas/openai.gs（ファイル openai.gs、doPost を包んで action 'openai' を足す、合言葉は元の doPost で確認）、キーはスクリプトプロパティ OPENAI_API_KEY（チャットに出さない）。呼び出しは tools/resize/openai_api.py（gen／edit／text、画像は gpt-image-2、medium で約30秒）。残高切れは 429 insufficient_quota → ユーザーにチャージを頼む。
- 完成デザインのファイル名は # を付けず番号だけ（2026-12-07 ユーザー指定、一度 # を残したが「番号だけの方がいい」に変更）：禁止文字の # はそのまま消す。register.py は注文が「#04975」などのWeb注文なら先頭に番号（04975_）を付ける。check.js・admin.js・admin_sync.py は元から注文番号が先頭（# は消える）。
- 生成サイトなしの試作（2026-12-07、まだ本番に使わない）：テンプレは変えない（ユーザー指定）。テンプレPSDは「現行のテンプレ(E-⚪︎⚪︎⚪︎)」（Drive フォルダ 1sMDr-5phbLWS2uevIeAUyqPA7cdZESWC）。取り出しは管理サイトの action 'tplCopy'（tools/gas/tplcopy.gs）でマイドライブ「テンプレPSD（自動）」にコピー → Mac mini の Google ドライブ（~/Library/CloudStorage/GoogleDrive-thkleeartswin@gmail.com/マイドライブ/テンプレPSD（自動）/E-◯◯◯.psd）。クラウドだけのファイルは VM から読むと「Resource deadlock avoided」→ device_stage_files（acknowledge_cloud_downloads）で落とすと読める（400MB まで。それより大きい PSD はフォルダを「オフラインで使用可能」に）。PSD はメモリを食うので tools/resize/psd_export.py でレイヤーごとの PNG に書き出し（Mac mini でも動く、psd-tools は --user で入れた）、tools/resize/psdmake.py が合成（人物フォルダが無い PSD は顔のあるレイヤーを人物に）。文字は textlayer（ChatGPT は日本語を間違える）。ポーズが合わない写真（胸から上だけ等）は不自然、ChatGPT でポーズ合わせ＋顔貼り戻しは未完成。今の結論：デザインは Decolino、仕上げ（頭の位置・文字・明るさ・顔チェック）はこちら。
- ChatGPT の文字（2026-12-07 ユーザー指定「チャッピーの方が文字いい」「自動のリサイズには組み込む」）：textopts.py が書体で入れた後に tools/resize/gpttext.py で豪華な文字に描き直す（文字の形に沿ったマスク・顔はマスク外）。ChatGPT に読み返させて依頼と一字も違わないか、顔が変わっていないか、文字のまわりにプレートを描いていないか（下地との差の中央値<30）、正面のはみ出しが書体版より悪くないかを確かめ、どれかだめなら書体のまま（TEXT_GPT=0 で止める）。文字はあごの下に顔の高さの45%以上あける（textlayer、赤坂エースで顔に近すぎた件）。
- ChatGPT の文字の後始末（2026-12-07 ユーザー指定「文字はGPT使え」「変わったところは修正しろ」）：gpttext.py は ChatGPT が描いた文字の画素だけを使い、ほかは文字なしの下地に戻す（腕・ブレスレットなどが消されても戻る）。漢字はコードポイントを添えて頼み、読み取りは横並びの部首を1字として読ませる。テンプレからの試作（psdmake）で写真の端で頭・髪が切れているときは、切れた所だけ ChatGPT で髪を描き足す（「キレてるところは自動で書き足せ」、ダイヤモンド玲）。切り抜きは Canva（勝手に Adobe に替えない）。
- テンプレで作ったデザインをLINEに流すときは、元のテンプレ画像（管理サイトの「テンプレ画像」）も一緒に送る（2026-12-10 ユーザー指定）：Apps Script の linePics_ がチェック画像（元写真）の次にテンプレ画像を足す。吹き出し5つを超えた分（タグありなど）は lineNotify_ の sendOne が続けてもう1回送る。保存だけで反映（時間トリガーは最新のコードで動く）。
- 修正のときは必ずAsanaを読み直してから作り直す（2026-12-10 ユーザー指定「写真が変わってる可能性がある」）：チャットでの修正も定期実行の修正も、get_task・get_attachments で写真・文字・仕様を確かめ、写真が差し替わっていれば新しい写真で作る。candidates.py fixsrc は asana_gid・元の添付gid・注意を返す（差し替わっていれば fill で写真を替えてから fixsrc をやり直す）。Decolino の修正（定期実行7分・37分）は写真が変わっていれば startFix ではなく makeProject で新しい写真から作り直して registerToSite（fixDone・force）。おまかせは omakase.py fix --photo/--text。
- LINEに流すときは「🛠 作成：」でどこで作ったかを書く（2026-12-10 ユーザー指定）：Apps Script の madeBy_（仕様の madeBy を優先、無ければ Decolino欄・テンプレ欄から：Decolino（生成サイト）／管理画面HP／おまかせ自動／リサイズ自動）。チャットで作って register.py するときは --made-by（例「チャット（ナノバナナ）」）を付ける。
- 背景の描き足しは ChatGPT（2026-12-10 ユーザー指定「背景の書き足しをGPTにして」、Adobe 生成拡張の代わり）：place.py → `python3 gptexpand.py DIR`（gpt-image-2 の編集＋マスクで input.png の外側だけ描かせる、約1分）→ `python3 finish.py DIR DIR/gpt_gen.jpg`（元の画素を重ね直すので人物・文字は描き直さない）。定期実行のリサイズ（4・19・34・49分）もこれ。残高切れ（429 insufficient_quota）のときだけ Adobe に戻してよい。
- 人物のまわりに必ず装飾を増やす（2026-12-11 ユーザー指定「ルールとして設定」、ダイヤモンド のあ）：どの作り方（Decolino・HP・おまかせ・ナノバナナ／生成サイトなし）でも（リサイズ＝元の背景をそのまま広げる依頼は除く）、人物の後ろ・まわり（頭の後ろの光輪や飾り枠、肩の左右の花・クリスタル・チェーン・光の線など）に飾りを入れ、無地や背景だけにしない。顔・髪・手にはかぶせない。ナノバナナで作るときは、デザインに人物まわりの飾りを足す編集をもう1回かけ、元の写真の人物（キャンバの切り抜き）を貼り戻す。文字は大きすぎず（正面の幅の6〜7割程度）、格好よく。
- タグの形の指定が無いときはスクエアの横向き（2026-12-13 ユーザー指定「タグは指定していなければ横向きで」）：spec_rules.py が tagAdj {"r":270} を付け、compose.py が --tag-adj に使う。ハート・ボトルなど形の指定があればそのまま。
- 人物は飾り枠の中に収める（2026-12-13 ユーザー指定、ダイヤモンド なき「人物が枠からはみ出てる」）：枠のあるデザインは、枠の下の線が人物の前を通るようにし、元写真の人物は枠の線より上だけ貼り戻す（線より下は貼らない）。写真の端でまっすぐ切れた体はナノバナナで袖・肩を描き足す。スキル orishan-person-deco。
- 完成デザインなど（place.py --kind content）は、ボトル正面の幅の1.5倍（仕上がり約620px）に収める（2026-12-14 ユーザー指定「ボトルを正面から見て全部見えるように、少しははみ出してもいい、ダイヤモンドなきくらい」。以前は正面の幅ちょうどで小さくなっていた）。FRONT_OVER で調整。
- 背景の描き足しはナノバナナ（2026-12-14 ユーザー指定「背景書き足しはナノバナナで、人物の顔が絶対に変わらないようにチェックして」）：place.py → `python3 nbexpand.py DIR`（灰色の外側だけを埋めさせ、特徴点で元の位置に合わせ直す）→ `python3 finish.py DIR DIR/gpt_gen.jpg` → `check.py one` で顔チェック（「そのまま」以外は facefix.py → もう一度チェック、それでもだめなら登録しない）。呼び出しは tools/resize/nb_api.py → 管理サイトの action 'gemini'（tools/gas/gemini.gs、キーはスクリプトプロパティ GEMINI_API_KEY、ユーザーが setGeminiKey で保存）。ナノバナナが使えない（未デプロイ・未設定・エラー）ときだけ gptexpand.py（ChatGPT）に戻す。
- 成分表を希望の依頼は自動で入れる（2026-12-15 ユーザー指定）：tools/resize/seibun_rules.py が Asana の「〇〇成分表必須」からお酒を決め（エリップ・パタゴン・ラシャス・ラルス・コント白／ロゼ・アイス・カンティア・テンタドール・王様・ノンアル白／赤（🍼））、compose.py（--task から自動、--seibun キー／--no-seibun）が裏（左右の端）の下の方（下端900px・幅≦300px・高さ≦330px）に元の画像のまま貼る。店のロゴがあるときはロゴをその上に縮めて置く。成分表入りのデザインは design_back.jpg。元データは Drive 12caNBpqHcvScRCB-c5Twb_GT4jTt26-H（画像は tools/resize/seibun/）。「成分表剥がさなくて」は入れない。銘柄不明・「LED成分表」は入れずに⚠️。
