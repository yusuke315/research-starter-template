# 設計の参考資料と採用理由

この文書はテンプレートの設計記録です。新しいテーマで使うときは、そのテーマに固有の問い・手法・引用文献を [研究計画](research-plan.md) に記録してください。以下のファイル名や初回実験の題材は、このテンプレートで選んだものです。

## テンプレートに採用した設計判断

初回実験はテンプレートに同梱した合成入力だけで実行できます。以下は、入力から採用判断までを確認し、次の担当者が作業を再開できるようにするための設計です。

| 設計判断 | 反映先 |
|---|---|
| 入力の同一性、設定、出力、評価値をまとめる。校正用と評価用のデータを分離し、採用基準に届かなかった場合も対象や失敗例を残す。 | [実験記録のひな形](../experiments/_template.md)、[記入例](../experiments/example.md) |
| 確認した範囲と次の一手を記録する。合成入力や保存済みデータによる結果と実機試験を区別し、結果から言える範囲を示す。 | [作業記録](../WORKLOG.md)、[実験記録のひな形](../experiments/_template.md) |
| 計算を小さい既知入力で試し、比較する手法には同じ評価データと条件を使う。時計の教材では、既知の時刻差を持つ合成データで補正前後を比較する。 | [実行例](../scripts/run_example.py)、[合成入力](../tests/fixtures/)、[結果の読み方](../experiments/example.md) |
| 研究計画、作業規則、検証結果の記入先を決める。別の文書で同じ判断を説明する必要が出たら、元の記録にリンクする。 | [README](../README.md)、[AGENTS.md](../AGENTS.md) |

## AIと共同で作業するための設計

| 資料が扱う実践 | テンプレートでの使い方 | 一次資料 |
|---|---|---|
| Googleは初期モデルを単純に保ち、学習を囲む基盤を独立にテストすることを勧めている（規則4・5）。 | 単純なベースラインを置く。評価コードは正解が分かる入力で確認してから研究データに適用する。 | [Google「Rules of Machine Learning」](https://developers.google.com/machine-learning/guides/rules-of-ml/) |
| OpenAIの開発チームは短い指示ファイルを文書への入口にし、Agents SDKでは変更内容に合わせて確認手順を指定している。 | 共通指示は [AGENTS.md](../AGENTS.md) に絞り、研究目的や個々の実験の詳細は、それぞれの記録へリンクする。 | [OpenAI「Harness engineering」](https://openai.com/index/harness-engineering/)・[Agents SDKのAGENTS.md](https://github.com/openai/openai-agents-python/blob/main/AGENTS.md) |
| Anthropicの長期作業例では、新しいセッションが進捗記録とGit履歴から作業を再開する。同社のスキル設計では、実際のタスクで失敗しやすい箇所を先に調べる。 | [WORKLOG.md](../WORKLOG.md) を再開の入口にする。同じ比較やレビューで手順の漏れが繰り返されたら、その作業をスキル化する。 | [長期作業の実装例](https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents)・[Agent Skillsの設計](https://www.anthropic.com/engineering/equipping-agents-for-the-real-world-with-agent-skills) |

他のCLIを併用するときも、共通指示の編集先を一つにできます。Gemini CLIではコンテキストファイルの読み込み名を設定できます。Claude Codeではバージョンと設定に合わせて、直接読み込む方法や既存の `CLAUDE.md` から `@AGENTS.md` を読み込む方法を選べます。[Gemini CLIのコンテキスト設定](https://geminicli.com/docs/cli/gemini-md/)・[Claude Codeのプロジェクト指示](https://code.claude.com/docs/en/memory)

## 研究データの扱いと結果の再生成

| 資料 | テンプレートでの判断 |
|---|---|
| [The Turing Wayのハンドブック](https://book.the-turing-way.org/)・[研究用テンプレート](https://github.com/the-turing-way/reproducible-project-template)、[Wilsonほか「Good Enough Practices in Scientific Computing」](https://doi.org/10.1371/journal.pcbi.1005510) | 原データを保持し、処理コードや生成結果と区別する。初版は `tests/fixtures/` の小さな入力、`scripts/` の処理、`results/example/` の出力で配置と再生成方法を示す。 |
| [ACM SIGSIM-PADS 2022の成果物審査ガイド](https://sigsim.acm.org/conf/pads/2022/blog/artifact-evaluation/) | 同会議の審査例では、最小例の動作を確認した後、論文の主張に照らして成果物を評価する。再現対象の図表の生成スクリプトを用意するという考え方を、[実験記録](../experiments/_template.md) から結果表の入力・コマンド・判定基準を引ける形にした。投稿時は投稿先・年度の案内を参照する。 |
| [国立情報学研究所 RDMkit-jp](https://rdmkit.rcos.nii.ac.jp/)・[Gebruほか「Datasheets for Datasets」](https://www.microsoft.com/en-us/research/publication/datasheets-for-datasets/) | [データ台帳](../data/README.md)にデータID・版、保管先、利用条件を残す。収録データを他の研究者が再利用する段階では、収集方法、対象の範囲、欠測・偏り、想定用途も説明する。 |

研究を始めるための手続きや外部サービスに入力できるデータは、プロジェクトによって異なる。開始条件がある場合は[研究計画](research-plan.md)から該当手順を参照し、データごとの利用条件は台帳に記録する。外部で実験記録を管理する場合は、共通の試行IDで[実験記録](../experiments/_template.md)と対応づける。

## 公開や反復運用が具体化したときの拡張

- 公開版を引用できる形で保存するときは、著者・リリース版・識別子をそろえ、`CITATION.cff` と公開先のメタデータを整える。[ZenodoのCITATION.cff案内](https://help.zenodo.org/docs/github/describe-software/citation-file/)
- AI生成の文章、図、掲載コードを含む投稿物を準備するときは、使用ツール、該当箇所、用途を原稿と対応づける。IEEEのガイドはIEEE刊行物向けの例であり、適用する開示方法は投稿先で確認する。[IEEEの著者向け案内](https://open.ieee.org/author-guidelines-for-artificial-intelligence-ai-generated-text/)
- 入力から図表までの手順が増えたら、ワークフロー管理を追加できる。探索的な自動実験では、変更できる実装と固定する評価手順を定めると比較しやすい。[Snakemake](https://github.com/snakemake/snakemake)・[autoresearchの実験手順](https://github.com/karpathy/autoresearch/blob/master/program.md)
