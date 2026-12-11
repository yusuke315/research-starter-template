# 研究開発スタートテンプレート

比較実験と記述研究を、問い・事前計画・試行・採用判断の順に記録するひな形です。合成データで試せます。受取人は、Git履歴のない配布ZIPだけで、採用した数値と当時の判定を検証できます。

## まず試す

ZIPを新しい空のフォルダへ展開し、このREADMEのある場所で次を実行します。Python 3.8以降の標準ライブラリを使います。

```bash
python3 scripts/run_example.py
python3 scripts/run_example.py --study descriptive
```

| 研究 | 新しい試行で確認する値 | 試行の保存先 |
|---|---|---|
| 時計の比較 | 校正オフセット40 ms。評価4イベントのMAEは補正前41 ms、補正後2 ms | `results/example/runs/` |
| 目録の記述 | 全8件のうち発行年の空欄2件。空欄率25.0% | `results/descriptive/runs/` |

各コマンドが出す `run_dir_relative` の下で、`status.json` が `succeeded` か確認します。結果表は `metrics.csv`、校正量・判定・入力・コード・両計画の照合値は `manifest.json` にあります。失敗したらその試行を残し、原因を直して同じコマンドを実行すると別のIDになります。

回帰テストは `python3 -m unittest discover -s tests` です。Gitを使うテストにはGitコマンドも使います。

## 受け取った採用結果を確かめる

配布時の[採用台帳](experiments/adoptions.tsv)に記載された2試行を対象にします。次の1行目で保存ファイルを照合し、出所を確認した資料について2行目で当時のコードと入力から結果を再生成します。当初の教材で採用後に改訂した計画と、今回の再生成結果への適用記録も同梱しています。

```bash
python3 scripts/check_handoff.py --verify-only
python3 scripts/check_handoff.py
```

2試行について `reproduced` が出たら、表示された `research_plan`（研究全体）と `experiment_plan`（個別）の**試行内の原文**を開きます。判定は、当時の各閾値に再生成値を当てはめて確認します。計算式、失敗から再試行までの記録、改訂後の判定、原文の取り違えを試す手順は[受取手順と採用記録](experiments/handoff.md)にあります。

## 自分の研究に使う

1. **配布用テンプレートZIPを新しい空の場所へ展開**し、展開されたフォルダに研究プロジェクト名を付けます。この教材のZIPは `python3 scripts/package_examples.py` で `dist/research-starter.zip` に作成できます。収録対象は[配布ファイル一覧](experiments/distribution-files.txt)に記載しています。Gitで管理する場合は、新しいフォルダで `git init` して開始します。テンプレート専用リポジトリから始める場合は、配布用タグの `git archive` を空の場所へ展開する方法も使えます。作業中のフォルダを丸ごとコピーすると、Git除外対象の原本・結果・Git履歴まで引き継がれます。新規プロジェクトのREADME冒頭に研究目的・対象範囲・利用方法を書きます。
2. [研究計画](docs/research-plan.md)に、今回の問い、比較や推定の対象、評価方法、結果を見て決めることを記入します。
3. [データ台帳](data/README.md)に、入力の入手方法・版・利用条件を登録します。
4. [実験記録のひな形](experiments/_template.md)を `experiments/<実験ID>.md` にコピーし、研究全体の計画と今回の実験計画を実行前に版固定します。固定した全体・個別計画のコピーを、各試行でコード・入力と一緒に保存します。各試行にその計画版を記入し、結果と解釈、図表を再生成する手順、採用試行の保管先を残します。
5. [引き継ぎ](WORKLOG.md)を更新し、次の担当者が開く実験記録を1つ示します。

新規にGit管理する場合、初回の `git add .` の後に `git ls-files --error-unmatch -- data/README.md` を実行すると、データ台帳がコミット対象か確認できます。独自の除外設定で台帳が対象から外れているときは、初回コミット前に `git add -f -- data/README.md` で台帳だけを追加します。

同梱コマンドは合成入力とv1原文の照合値を実装に固定しています。自分の入力を使う際は、新しい実験ID・登録済みの入力版・確定した両計画・判定を使う研究用コマンドを作り、小さな既知入力で検算します。最初の研究用コマンドができたら、「まず試す」と下の入口、[AGENTS.md](AGENTS.md)の検証手順を一緒に更新します。実行・復元スクリプト、最小入力、テスト、事前計画、実験の記入例について、参照先と期待値がそろっていることを確認します。合成例を教材として残す場合は研究用の入口を別に示し、取り除く場合はデータ台帳・引き継ぎ・設計記録からのリンクも更新します。

## 目的別の入口

| やりたいこと | 入口 |
|---|---|
| AIに作業を依頼する | [AGENTS.md](AGENTS.md) |
| 仮説・評価指標・判定基準を決める | [研究計画](docs/research-plan.md) |
| データを探す・登録する | [データ台帳](data/README.md)、[時計CSV](tests/fixtures/clock_pairs.csv)、[目録CSV](tests/fixtures/catalog_years.csv) |
| 実験を計画・再実行する | [実験の付け方](experiments/README.md)、[スクリプト](scripts/run_example.py) |
| 前回の続きから始める | [WORKLOG.md](WORKLOG.md) |
| この構成を選んだ根拠を知る | [参考資料と設計判断](docs/design-sources.md) |

## ライセンス

このテンプレートは[MITライセンス](LICENSE)で提供します。外部の参考資料・論文は、それぞれの著作権と利用条件に従います。
