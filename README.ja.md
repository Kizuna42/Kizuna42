# 石野 絆　Kizuna Ishino

**フリーランスのフルスタックエンジニア**　[English](https://github.com/Kizuna42/Kizuna42/blob/main/README.md) · [X](https://x.com/kishino_42)

TypeScript と PHP で、画面の操作からデータベースの整合性までを設計・実装しています。日本語の資料を対象に、キーワード検索とベクトル検索を組み合わせた検索システムも開発しました。42 Tokyo では C と C++ でシェル、通信、描画を学んでいます。

## 代表作品

<table>
<tr>
<td width="50%" valign="top">
  <a href="https://github.com/Kizuna42/fleamarket-app"><img src="https://raw.githubusercontent.com/Kizuna42/fleamarket-app/main/docs/catalog.jpg" width="100%" alt="商品の価格・状態・販売状況を比べられる一覧"></a>
  <p><strong><a href="https://github.com/Kizuna42/fleamarket-app">Fleamarket</a></strong><br><sub>PHP · Laravel · MySQL</sub></p>
  <p>一点物を出品し、購入履歴までたどれるフリマです。2人が同時に注文しても、注文が成立するのは1件です。</p>
  <a href="https://github.com/Kizuna42/fleamarket-app/blob/main/src/tests/mysql-purchase-race.php">同時注文のテスト</a>
</td>
<td width="50%" valign="top">
  <a href="https://github.com/Kizuna42/ROI"><img src="https://raw.githubusercontent.com/Kizuna42/ROI/main/docs/estimate.jpg" width="100%" alt="請求処理の自動化にかかる費用と回収期間の試算"></a>
  <p><strong><a href="https://github.com/Kizuna42/ROI">ROI Studio</a></strong><br><sub>React · TypeScript</sub></p>
  <p>月額費用を動かして投資の回収時期を確かめられます。グラフ・感度分析・レポートは同じ計算結果を使います。</p>
  <a href="https://github.com/Kizuna42/ROI/blob/main/src/models/ROICalculator.ts">計算モデル</a>
</td>
</tr>
<tr>
<td width="50%" valign="top">
  <a href="https://github.com/Kizuna42/AIagent"><img src="https://raw.githubusercontent.com/Kizuna42/AIagent/main/docs/demo.jpg" width="100%" alt="資料検索の結果と番号付きの出典"></a>
  <p><strong><a href="https://github.com/Kizuna42/AIagent">AIagent</a></strong><br><sub>Next.js · TypeScript</sub></p>
  <p>回答の番号から出典をたどれます。公開資料を使ったローカル検索は、アカウントやAPIキーなしで試せます。</p>
  <a href="https://github.com/Kizuna42/AIagent/blob/main/lib/research.ts">資料検索の実装</a>
</td>
<td width="50%" valign="top">
  <a href="https://github.com/Kizuna42/push_swap"><img src="https://raw.githubusercontent.com/Kizuna42/push_swap/main/docs/replay.jpg" width="100%" alt="2つのスタックで整数を並べ替える途中経過"></a>
  <p><strong><a href="https://github.com/Kizuna42/push_swap">push_swap</a></strong><br><sub>C · JavaScript</sub></p>
  <p>11種類の命令で整数を並べ替えます。Cが出力した手順をブラウザで1手ずつ進めたり戻したりできます。</p>
  <a href="https://github.com/Kizuna42/push_swap/blob/main/tests/replay.test.cjs">再生テスト</a>
</td>
</tr>
</table>

## もう少し中を見たい方へ

- [minishell](https://github.com/Kizuna42/minishell) では、コマンドの解析からパイプやリダイレクトの実行までを C で実装しました。[端末を使うテスト](https://github.com/Kizuna42/minishell/blob/main/tests/interactive.py)で割り込みや複数のヒアドキュメントを確認できます。
- [cub3D](https://github.com/Kizuna42/cub3D) は迷路を一人称視点で描きます。[天文台の画面](https://github.com/Kizuna42/cub3D/blob/main/docs/observatory.png)と、[経過時間に応じて進む処理](https://github.com/Kizuna42/cub3D/blob/main/src/game/movement.c)を見比べられます。
- [ft_irc](https://github.com/Kizuna42/ft_irc) では、複数人の入退室や招待を C++98 で処理します。[会話テスト](https://github.com/Kizuna42/ft_irc/blob/main/tests/conversation.py)はローカルだけで動きます。

[Webアプリ、システム、Cの基礎を含む全18作品](https://github.com/Kizuna42/Kizuna42/blob/main/PROJECTS.md)
