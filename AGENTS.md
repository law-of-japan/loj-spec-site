# AGENTS.md

このリポジトリで作業するAIエージェント向けの手引きである。利用者向けの説明は[README](README.md)にある。

## このリポジトリ

- [loj-spec](https://github.com/law-of-japan/loj-spec)の規範仕様を、読みやすく組版したサイト（HTMLとPDF）を作る生成器である。
- 仕様の本文はloj-specが正である。本リポジトリに仕様の本文の写しを置かない。生成のたびに、loj-specのcheckoutから`git show`で読む。
- 生成物は規範ではない。本文の意味を変える加工（言い換え、要約、要求の語の追加・削除）をしない。加えてよいのは、組版と、読む助け（節番号、用語の注、適合ケースの一覧、差分）だけである。読む助けは、規範と取り違えない見た目と説明にする。

## 構成

| 場所 | 内容 |
|---|---|
| `loj_spec_site/build.py` | 生成の本体。組ごとのページ、検索の索引、PDF、入口のページを作る |
| `loj_spec_site/combos.py` | loj-specの対応表の読み取りと、組の版の導出 |
| `loj_spec_site/diffs.py` | 要件IDで対応させた版の差分 |
| `loj_spec_site/assets/` | ページの雛形、CSS、JavaScript、アイコン |
| `loj_spec_site/assets/dads/` | 取り込んだデジタル庁デザインシステムのトークン。編集しない |
| `config.json` | 対象の組と読むタグ、差分を取る版の組 |
| `tests/` | 単体テスト |

## 検査

変更したら、次を実行して両方が成功することを確かめる。

```sh
python -m unittest discover -s tests -v
python -m loj_spec_site.build --spec ../loj-spec --out dist
```

- 生成したページで、内部リンクが壊れていないこと、アンカーが重複していないことを確かめる。
- 生成物（`dist/`）はコミットしない。

## 気を付けること

- 要件IDは版ごとに意味を持つ。差分の「変更」は、同じ番号の規則の本文の違いを示すだけであり、規則が同じであることを意味しない。
- 公開した版の読み取りはタグに固定する。草案は`config.json`の`draftRef`（既定は`origin/main`）から読み、その時点を画面に示す。
- GitHub Actionsのactionは、`uses:`に完全な版のタグ（`@v7.0.1`等）を書き、commitは`.github/workflows/actions.lock`で固定する。`uses:`を変えたら`gh actions-lock`を実行し、`actions.lock`の変更を同じPRに含める。`actions.lock`は手で編集しない（README「GitHub Actions の依存の固定」）。
- 色は`site.css`の意味の変数（`--ink`、`--accent`など）で書き、値はDADSのトークンを参照する。色の値を直に書かない。意味の変数を足したら、暗い配色にも値を与え、`tests/test_contrast.py`の組に加える。
- 日本語で、である体で書く。
