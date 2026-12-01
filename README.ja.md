<p align="center"><img src="brand/app-icon.svg" width="128" alt="pixelflow-preset-skill のアイコン"></p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="brand/logo/pixelflow-preset-skill-wordmark-white.svg">
    <img src="brand/logo/pixelflow-preset-skill-wordmark-black.svg" height="48" alt="pixelflow-preset-skill">
  </picture>
</p>

<p align="center"><b>台本から PixelFlow のプリセットを作る。</b><br>
PIXELHUE のスイッチャー（P10・P20・Q8・P80）向けの Agent Skill です。PixelFlow のプロジェクトファイルにプリセットを書き込み、開く前に全スクリーンを点検します。</p>

<p align="center">
  <a href="#インストール"><b>インストール</b></a> ·
  <a href="references/SCENES.md">場面表の書き方（英語）</a> ·
  <a href="#配置の型">配置の型</a> ·
  <a href="#よくある質問">よくある質問</a> ·
  <a href="README.md">English</a>
</p>

<p align="center">
  <a href="https://github.com/kajisho5/pixelflow-preset-skill/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/kajisho5/pixelflow-preset-skill/actions/workflows/ci.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-blue.svg"></a>
  <img alt="Python 3.11+" src="https://img.shields.io/badge/python-3.11%2B-blue.svg">
</p>

![架空のシンポジウムのプリセット14件。プロジェクターは4K、返しはHD](docs/images/example-symposium-4k.png)

> **非公式のツールです。** Pixelhue Technology Ltd. とは関係がなく、同社の承認も受けていません。
> PIXELHUE は Pixelhue Technology Ltd. の商標です。

## できること

仕込みでいちばん時間がかかるのは、プリセット作りです。台本を読んで、場面ごとに各スクリーンに何を出すか決めて、全部クリックで入れていく作業です。

このスキルを入れると、AI（Claude Code など Agent Skills に対応したもの）がその部分を引き受けます。

1. PixelFlow でスクリーンと出力を作り、プリセットを1件保存して、プロジェクト（.uprj）を書き出す。
2. AI がプロジェクトと台本を読み、**場面表**（場面ごとに各スクリーンに何を出すか）を作る。
3. 人が場面表を確認する。AI が**新しい**プロジェクトファイルにプリセットを書き込み、点検する。
4. PixelFlow で開いて、プリセットを呼び出して確かめる。

元のファイルは書き換えません。

## インストール

フォルダをスキルの置き場所にコピーします。Claude Code の場合：

```sh
git clone https://github.com/kajisho5/pixelflow-preset-skill ~/.claude/skills/pixelflow-preset-skill
```

特定のプロジェクトだけで使うときは、そのプロジェクトの `.claude/skills/pixelflow-preset-skill` に置きます。ほかの AI の場合は、それぞれの説明書でスキルの置き場所を確認してください。

Python 3.11 以上が必要です。ほかに入れるものはありません。

使うときは、たとえば「この台本で PixelFlow のプリセットを作って。Screen 1 がプロジェクター、Screen 2 が返し」と頼んで、.uprj と台本を渡します。

## AI を使わずに使う

```sh
python3 scripts/pfpreset.py inspect  show.uprj                       # スクリーン・入力・プリセットの一覧
python3 scripts/pfpreset.py layouts  --size 3840x2160                # そのスクリーンでの配置の型の位置
python3 scripts/pfpreset.py apply    show.uprj scenes.json -o out.uprj
python3 scripts/pfpreset.py verify   show.uprj out.uprj              # 点検。失敗があると終了コード 1
python3 scripts/pfpreset.py resync   resaved.uprj -o aligned.uprj    # PixelFlow で保存し直したあと
```

場面表の例：

```json
{
  "screens":  { "projector": "Screen 1", "return": "Screen 2" },
  "sources":  { "PC": "In 1-HDMI", "ARS": "In 2-HDMI", "CAM": "CAM" },
  "defaults": { "return": "same:projector" },
  "presets": [
    { "name": "01 スライド",          "projector": { "layout": "full",   "sources": ["PC"] } },
    { "name": "02 スライド＋カメラ",  "projector": { "layout": "pip-br", "sources": ["PC", "CAM"] },
                                      "return":    { "layout": "full",   "sources": ["PC"] } },
    { "name": "03 投票",              "projector": { "layout": "two-up", "sources": ["PC", "ARS"] },
                                      "return":    { "layout": "full",   "sources": ["ARS"] } }
  ]
}
```

- `screens`：スクリーンに付ける呼び名と、PixelFlow 上のスクリーン名の対応
- `sources`：入力端子の呼び名（端子名をそのまま書いてもよい）
- `defaults`：プリセットで書かなかったときの中身。`"same:projector"` は「プロジェクターと同じ」
- `presets`：呼び出す順に並べる

位置は、配置の型のほかに、ピクセル `[x, y, 幅, 高さ]` や、％指定 `{"box": [x, y, 幅, 高さ]}` でも書けます。詳しくは [references/SCENES.md](references/SCENES.md)（英語）を見てください。

## 配置の型

32種類あります。スクリーンの実際の大きさから計算するので、同じ場面表が HD でも 4K でも横長でも使えます。

カメラを細い縦長で出す型は、カメラの 16:9 の形を保ったまま左右を切るので、スライドの横に出しても演者がつぶれません。パネル3人・5人用の型と、手話通訳をスライドに重ねず横に出す型もあります。

![配置の型の一覧](docs/images/layouts.png)

横長スクリーン（LED、複数台つなぎのプロジェクター）専用の型もあります。

![架空の発表会、48:9 の LED でのプリセット](docs/images/example-wide-led-wall.png)

細いカメラ・パネル・手話通訳の見本です。

![架空のセミナーのプリセット10件。細いカメラ、パネル、手話通訳、L字](docs/images/example-talk-strips.png)

プロジェクター1台と、役割の違う返しモニター5台の見本です。

![架空の基調講演、返し5台のプリセット7件](docs/images/example-five-returns.png)

ほかの見本（すべて架空）は [`examples/`](examples) にあります。

## 現場の定番集

[references/PATTERNS.md](references/PATTERNS.md)（英語）に、講演・パネル・オンライン登壇者のいる会・LED での定番の組み方を、出典つきでまとめました。カメラの窓を演台と同じ側に置く理由、手話通訳の窓の大きさ、返しモニターごとの役割、オンラインの映像が切れたときの予備などです。AI はこれを読んで、台本に書かれていないプリセットも提案します。

## 点検の内容

`verify` は、新しいファイルを元のファイルと比べて確かめます。

- 先頭の改ざん検知の値、ファイルの構造、中の zip が正しく、変わったのはプロジェクトのデータベースだけ
- データベースの整合性チェックが通る
- 足したプリセット・書き換えたプリセットが、今のスクリーンを正しく指している
- レイヤーの位置を2か所に書く記録が食い違っていない
- どのレイヤーも存在するスクリーンに属している
- 端を隠す設定（マスク）と、入力の一部を切り出す設定（クロップ）の値が食い違っていない
- スクリーンからはみ出したレイヤーと、クロップを使うレイヤーは「注意」として知らせる

## PixelFlow で確かめた範囲

PixelFlow の P20 シミュレーション（プロジェクトのデータベース 1.0.22、機材 V2.0.0）で確かめました。1920×1080 のスクリーン2面へのプリセットの追加と置き換え、キャンバスの原点から離れた位置にあるスクリーン、保存し直したあとの合わせ直しです。

**まだ実機で確かめていないもの：** 4K のスクリーン、複数の出力でできたスクリーン、横長用の型、細いカメラの型（マスクとクロップ）、ほかのバージョンの PixelFlow、実際の機材。本番の前に、必ず PixelFlow で開いて全プリセットを見てください。気づいたことは [Issues](https://github.com/kajisho5/pixelflow-preset-skill/issues) に送ってもらえると助かります。

## できないこと

- メインスクリーンだけが対象です。AUX スクリーンには書き込みません。
- スクリーン・出力・入力の設定は PixelFlow で行います。
- 書き込むレイヤーのマスク・クロップ・キー・枠などの効果はオフになります。
- ファイルを作るだけで、スイッチャー本体とは通信しません。

## よくある質問

**元のプロジェクトファイルは変わりますか？** 変わりません。新しいファイルに書き出し、同じ名前のファイルがあれば止まります。

**なぜプリセットを1件保存しておく必要があるのですか？** プリセットの記録は項目がとても多いので、PixelFlow が保存したプリセットの形を写し、分かっている部分だけを書き換えているためです。

**保存し直したらプリセットがずれました。** PixelFlow は保存のたびにスクリーンの番号を振り直します。新しいファイルに `resync` をかけてください。

**ファイルの形式は公開されていますか？** メーカーからは公開されていません。分かっていることは [references/FILE_FORMAT.md](references/FILE_FORMAT.md)（英語）にまとめています。

## ライセンス

[MIT](LICENSE)。PIXELHUE と PixelFlow は Pixelhue Technology Ltd. の製品名で、このツールが何に対応しているかを示すためだけに使っています。
