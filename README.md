# loj-spec-site

[LoJ規範仕様（loj-spec）](https://github.com/law-of-japan/loj-spec)を、読みやすく組版して公開するためのサイトの生成器である。

- 組み合わせて使える版の組（[spec/README.md](https://github.com/law-of-japan/loj-spec/blob/main/spec/README.md#組み合わせて使える版)）のうち、[基準](#ページを作る組)に当たるものに、1組につき1枚のHTMLとPDFを作る。
- 本文は手を加えずに組版するだけである。規範の正はloj-specのMarkdown・JSON Schema・EBNF・適合データであり、本サイトと食い違う場合はそちらに従う。
- 本サイトは規範ではない。節番号、用語の注、適合ケースの一覧、版の差分は、読む助けとして本サイトで付けたものである。

## 作るもの

| 機能 | 内容 |
|---|---|
| 組ごとのページ | 組に含まれる版の章を、規範仕様の入口・用語集とともに1ページにまとめる。版をまたぐリンクはページの中で完結させる |
| 要件ごとのURL | `<組>/#DISP-01` のように、要件IDで直接開ける |
| 検索 | 要件ID・見出し・本文を検索する（`/` キー）。要件IDの完全一致を最優先にする |
| 用語の注 | 用語集の語に、意味を示す注を付ける（各節で最初に出たところだけ） |
| 適合ケース | 各要件に、その要件IDを`requirements`に挙げた適合ケースの一覧を付ける |
| 版の差分 | 要件IDで対応させた、前後の版との差分。草案の版との差分と、公開後の修正を含む |
| PDF | 同じHTMLを印刷用のスタイルでPDFにする（差分は含めない）。1ページ目に、組・タグ・commit・日付と、規範の正ではない旨の注記を出す |

公開した版はタグ（例: `loj/v1alpha2`）から、草案はloj-specの`main`から読む。

## ページを作る組

公開した組のうち、法令データが使っているものにページを作る。すべての組には作らない。種類の版が上がるたびに組が増え、ほとんど同じ本文のページが並ぶためである（[#14](https://github.com/law-of-japan/loj-spec-site/issues/14)）。

- 公開した組とは、対応表で草案と示していない組をいう。
- 法令データが使っている組とは、law-of-japanの法令リポジトリの正本ブランチにあるファイルと、登録台帳の`schemaVersion`が当たる組をいう。字体注記のない法令のように二つ以上の組に当たるときは、番号の最も小さい組とする。
- 使われていなかった組を法令データが使い始めたら、ページを加える。
- 草案の組にはページを作らず、差分で示す。
- 公開した組でも、使う版が草案しかない種類は、ページの章にせず、草案としてloj-specの`main`へリンクする。
- ページのない組も、対応表にあるものはすべて入口に並べる。`loj`の版が同じページがあれば、違いの最も少ないページとの違いを示し、なければ各版の本文へリンクする。一覧は対応表から作るので、手で直さない。
- 一度公開したページとそのURL（`<組>/#DISP-01`等）は、使う法令データがなくなっても残す。

## 見た目

見た目は[デジタル庁デザインシステム](https://design.digital.go.jp/dads/)（DADS）に基づく。DADSのデザイントークン（MIT）を[loj_spec_site/assets/dads/](loj_spec_site/assets/dads/)に取り込み、`site.css`から参照する。取り込んだ版と更新の手順は、そのディレクトリのREADMEにある。

- 明るい配色、文字の大きさと行送り、リンク、フォーカスの表示はDADSに従う。
- 暗い配色（OSの設定が暗いとき）は、DADSに定義がないため、本サイトが独自にDADSのトークンから組んだものである。画面だけに使い、印刷とPDFは常に明るい配色である。
- DADSに基づくことと、本サイトがデジタル庁の作成でないことを、各ページとPDFの末尾に示す。
- 主な色の組のコントラスト比（文字は4.5:1以上、入力欄の枠などは3:1以上）を、明るい配色と暗い配色の両方について単体テストで確かめる。

## 使い方

Python 3.10以上と、loj-specのcheckout（タグとmainを含む）が要る。PDFを作るには、ChromeかEdgeが要る。

```sh
git clone https://github.com/law-of-japan/loj-spec ../loj-spec
python -m pip install -r requirements.txt
python -m loj_spec_site.build --spec ../loj-spec --out dist
```

- `dist/index.html` が入口、`dist/<組>/index.html` が組ごとのページ、`dist/<組>/loj-<組>.pdf` がPDFである。
- PDFを作らないときは `--no-pdf` を付ける。ブラウザを指定するときは `--browser <実行ファイル>` を付ける。
- 対象の組と差分の組は [config.json](config.json) で定める。入口には、ページのある組が書いた順（新しい組が先）に並び、その後に、対応表のほかの組が公開・草案の順に並ぶ。
- 組に含まれる版は`config.json`に書かず、loj-specの`main`の`spec/README.md`の対応表と、再構築報告・登録台帳の版の表から導く。組のタグの表には、後から加わった組がないためである。表を読めないとき、組の行がないとき、導いた版がタグにないときは、生成を止める。
- 組を足すときに書くのは、番号（`number`）、URLの名前（`slug`）、組のすべての版を含むタグ（`tag`。組で使う版が後から公開されたら、その版を含むタグに選び直す。例: 組3・組5は、後から公開された再構築報告の版を含む`loj-rebuild/v1alpha2`から読む）、登録台帳の版（`registry`）である。登録台帳は、一つの組で読める版が複数あるので、載せる版を選んで書く。ほかの章との相互のリンクがページの中で完結する版を選ぶ（組1・3・5は`loj-registry/v1alpha1`、組11・13は`loj-registry/v1alpha3`）。差分（`diffs`）は手で書く。
- 適合ケースのスイートがない版は、`withoutSuite`に書く。書いていない版に`manifest.json`がないときも、書いた版にあるときも、生成を止める。
- `config.json`での版の扱い（草案か、公開した版か）が、loj-specの`main`の`spec/README.md`にある版の状態と食い違うときは、生成を止める。草案が公開されたら、参照をタグに変え、「草案」の表示を除く。

## テスト

```sh
python -m unittest discover -s tests -v
```

- 配色の振る舞いを確かめるテスト（`tests/test_theme.py`）はブラウザを使う。ブラウザが無いときやDOMの読み取りが使えないときは、そのテストだけ自動的に止まる。ブラウザを選ぶときは `LOJ_THEME_BROWSER` に実行ファイルのパスを指定できる。

## 公開

[Pages](.github/workflows/pages.yml) のワークフローが、`main`への変更のとき、毎日1回、手動の実行のときに、サイトを作ってGitHub Pagesに公開する。草案の差分を新しく保つため、毎日作り直す。

## GitHub Actions の依存の固定

ワークフローが使う Actions は、`.github/workflows/actions.lock` に記録したコミットで実行されます（[Workflow dependency lockfiles](https://docs.github.com/en/actions/concepts/security/workflow-dependency-lockfiles)、[loj-spec#249](https://github.com/law-of-japan/loj-spec/issues/249)）。このファイルは `gh actions-lock` が生成するもので、手で編集しません。

- 準備：`gh extension install github/gh-actions-lock`
- ワークフローを加えたとき、`uses:` を変えたとき：リポジトリの根で `gh actions-lock` を実行し、ワークフローと `actions.lock` の変更を同じPRに含めます。`@v4` のような参照は、`@v4.4.0` のような完全なタグに書き換わります。
- 記録したコミットを上流の新しいコミットへ進めるとき：`gh actions-lock --relock` を実行します。
- `--accept-moved` は、記録したコミットが上流から消えた理由を確かめるまで使いません。
- PRでは、`verify-lockfile` ワークフローが `gh actions-lock --verify` で食い違いを検査します。手元では、`gh actions-lock --verify-local` でネットワークを使わずに確かめられます。
- レビューでは、`actions.lock` の差分で、加わった・変わった依存の `commit` と出所（`owner_id`・`repo_id`）が意図したものかを確かめます。lockfile は意図しない変更を防ぐもので、依存が安全であることを保証するものではありません。

## ライセンス

[MIT](LICENSE)
