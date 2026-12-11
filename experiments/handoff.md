# 採用結果を受け取って確かめる

対象は2026-12-11に公開用の合成教材として新しく実行した時計の比較と目録の全数調査。採用担当はテンプレート検証担当。各研究で2回実行し、1回目の失敗を記録した後、同じ計画で実行した2回目の結果を採用した。

ホスト名を取得しないコードから、Git履歴のない一時ディレクトリで4試行を生成した。旧試行の原記録を上書きしたものではない。入力・研究全体計画v1・個別計画v1は既存のバイト列を維持し、v1文書内の日付は計画を定めた日を示す。各試行の `host` は `redacted`、成功manifestの `git_head` と `git_source_dirty` は `null`。採用後に既存のv2基準を同じ結果へ適用した。

## 1. 採用試行を特定する

[採用台帳](adoptions.tsv)の各行に、採用日時（UTC）、実験ID、試行ID、採用時に控えたmanifestのSHA-256、研究全体・個別の原文パスとSHA-256がある。試行は `experiments/evidence/<実験ID>/<試行ID>/` にある。日時順で最新の試行を選ぶと、受取後に自分で行った試行を引用してしまう。

| 研究・順序 | 試行ID（UTC開始時刻を含む） | 原記録 | 採否・分母 |
|---|---|---|---|
| 時計の比較・失敗 | 20261211T112449246842Z-2ed24118e5484331b2bb969ba8b15011 | [状態・取得した原文の照合値](evidence/example-clock-offset/20261211T112449246842Z-2ed24118e5484331b2bb969ba8b15011/status.json) | 入力の版違いで結果表を作成せず、評価から除外 |
| 時計の比較・再試行 | 20261211T112449316407Z-d12b3099781b4b97ab3c2827013cc684 | [状態](evidence/example-clock-offset/20261211T112449316407Z-d12b3099781b4b97ab3c2827013cc684/status.json)・[manifest](evidence/example-clock-offset/20261211T112449316407Z-d12b3099781b4b97ab3c2827013cc684/manifest.json)・[結果表](evidence/example-clock-offset/20261211T112449316407Z-d12b3099781b4b97ab3c2827013cc684/metrics.csv) | 指定の入力版に戻して成功。当初の基準を満たして採用 |
| 目録の記述・失敗 | 20261211T112521415219Z-7f435d9a6d944b8f97b41226b56d80cc | [状態・取得した原文の照合値](evidence/example-catalog-coverage/20261211T112521415219Z-7f435d9a6d944b8f97b41226b56d80cc/status.json) | 入力の版違いで結果表を作成せず、評価から除外 |
| 目録の記述・再試行 | 20261211T112521477545Z-0e46df7aa82e44a58e4de4b96082c516 | [状態](evidence/example-catalog-coverage/20261211T112521477545Z-0e46df7aa82e44a58e4de4b96082c516/status.json)・[manifest](evidence/example-catalog-coverage/20261211T112521477545Z-0e46df7aa82e44a58e4de4b96082c516/manifest.json)・[結果表](evidence/example-catalog-coverage/20261211T112521477545Z-0e46df7aa82e44a58e4de4b96082c516/metrics.csv) | 指定の入力版に戻して成功。当初の基準を満たして採用 |

## 2. 保存した原文を照合し、再生成する

ZIPを空のフォルダに展開し、READMEのある場所で実行する。

```bash
python3 scripts/check_handoff.py --verify-only
python3 scripts/check_handoff.py
```

最初のコマンドは台帳とmanifestを突き合わせ、両計画原文、実行した全コード、入力、結果CSV、終了状態まで照合する。2行目は照合済みのファイルを一時フォルダにコピーして、保存コードをその場で起動する。2試行とも `reproduced` であればCSVのバイト列とmanifestの検算値・判定が一致した。一時領域を指定する場合は既存の保存先を `--work-dir` で渡す。単独の試行を検証するコマンドは[復元手順](example.md#採用した試行を復元する)にある。

| 採用試行 | 実行時のコード | 実際に読んだ入力 | 当時の研究全体計画 | 当時の個別計画 |
|---|---|---|---|---|
| 時計の比較 | [run_example.py](evidence/example-clock-offset/20261211T112449316407Z-d12b3099781b4b97ab3c2827013cc684/snapshot/scripts/run_example.py) | [clock-pairs-example v1](evidence/example-clock-offset/20261211T112449316407Z-d12b3099781b4b97ab3c2827013cc684/snapshot/tests/fixtures/clock_pairs.csv) | [synthetic-studies v1](evidence/example-clock-offset/20261211T112449316407Z-d12b3099781b4b97ab3c2827013cc684/snapshot/docs/plans/synthetic-studies-v1.md) | [example-clock-offset v1](evidence/example-clock-offset/20261211T112449316407Z-d12b3099781b4b97ab3c2827013cc684/snapshot/experiments/plans/example-clock-offset-v1.md) |
| 目録の記述 | [run_example.py](evidence/example-catalog-coverage/20261211T112521477545Z-0e46df7aa82e44a58e4de4b96082c516/snapshot/scripts/run_example.py)、[describe_example.py](evidence/example-catalog-coverage/20261211T112521477545Z-0e46df7aa82e44a58e4de4b96082c516/snapshot/scripts/describe_example.py) | [catalog-years-example v1](evidence/example-catalog-coverage/20261211T112521477545Z-0e46df7aa82e44a58e4de4b96082c516/snapshot/tests/fixtures/catalog_years.csv) | [synthetic-studies v1](evidence/example-catalog-coverage/20261211T112521477545Z-0e46df7aa82e44a58e4de4b96082c516/snapshot/docs/plans/synthetic-studies-v1.md) | [example-catalog-coverage v1](evidence/example-catalog-coverage/20261211T112521477545Z-0e46df7aa82e44a58e4de4b96082c516/snapshot/experiments/plans/example-catalog-coverage-v1.md) |

各リンクは試行の `snapshot/` 内の実体を開く。採用当時のコードのバイト列はmanifestの `code_sha256`、入力は `inputs_sha256` で個別に照合できる。ZIPに付けた照合値は、受け取った資料内の取り違えを調べるもの。配布元との同一性も確かめる場合は、採用時の控えやZIPのSHA-256を別経路で照合する。

## 3. 当時の判断を手計算する

| 研究 | v1の原文を使った検算と判定 | 採用後にv2で同じ値を再評価 |
|---|---|---|
| 時計の比較 | 校正差37, 39, 41, 43 msの中央値は40 ms。別の4件の補正前MAEは (38+40+42+44)/4 = 41 ms。補正後MAEは (2+0+2+4)/4 = 2 ms。個別計画の3つの既知値に一致し、全体計画の「補正前より小さく、2 ms以下」も満たすので採用 | 上限を1 msとする新用途では2 msが超過。新用途への採用は保留。[研究全体v2](../docs/plans/synthetic-studies-v2.md)・[時計の個別v2](plans/example-clock-offset-v2.md) |
| 目録の記述 | C01〜C08を各1回数え、発行年が空文字のC02・C07も分母に含める。2/8 × 100 = 25.0%。全数を数えて許容算出誤差0ポイントを満たし、空欄率も上限25%以下なので年別集計の入力候補に採用 | 上限10%の用途では25%が超過。発行年の補完が必要。[研究全体v2](../docs/plans/synthetic-studies-v2.md)・[目録の個別v2](plans/example-catalog-coverage-v2.md) |

v2文書には基準を定めた日、今回の再評価日時、対象の新しい試行IDがある。上表のv2欄は採用後に行った事後再評価で、試行数・独立単位数・数値はv1の採用結果に基づく。2件とも合成入力の確認で、実際のセンサーや他の目録への推定は行っていない。

## 4. 取り違えと再試行を追試する

```bash
python3 -m unittest discover -s tests -p test_handoff.py -v
```

`test_wrong_original_in_each_study_and_role` は採用試行の作業用コピーで、研究全体・個別を1ファイルずつ置換する。各ファイルで「同じ役割の改訂後の原文」と「もう一方の役割の原文」を試す。2研究 × 2役割 × 2種類の8条件で照合が終了コード1となり、不一致の原文パスが示されることを検査する。原文を戻した後の両試行の照合もテストに含む。

試行失敗も再現するには、新しく展開した作業用コピーで、対象研究の入力CSVの末尾に改行1バイト（LF）を加え、[初回実行コマンド](../README.md#まず試す)を実行する。固定入力のSHA-256不一致で終了1となり、新しい試行の `status.json` に `failed` と工程 `evaluate` が残る。上表の採用試行の入力を作業用コピーに戻して再実行すると、別のIDで成功する。失敗試行の `status.json` にある `captured_sha256` で、その試行が実際に取得した各ファイルのバイト列を照合できる。

## 配布用ZIPを作り直す

`python3 scripts/package_examples.py` は[配布ファイル一覧](distribution-files.txt)に明記した相対パスを `dist/research-starter.zip` に格納する。この一覧は同梱の合成2研究専用で、LICENSE、失敗2試行と採用2試行を含む。旧4試行は公開ツリーと一覧の双方から除外している。自分の研究では、共有できるファイルと各試行を選び、採用時の台帳・復元資料を用意する。配布ZIPを新しい空の場所へ展開し、手順2・3を通してから引き渡す。

[検証結果と過去の監査記録](../docs/handoff-audit.md)
