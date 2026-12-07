# moNa2 v2 (DYA Studio 対応版)

このリポジトリは [moNa2 v2](https://github.com/sayu-hub/zmk-config-moNa2) 用 ZMK Config を、[cormoran](https://github.com/cormoran) さんが公開している **[DYA Studio](https://studio.dya.cormoran.works/)** に対応させたものです。

DYA Studio は ZMK Studio をベースに、

- キーマップ／レイヤーの GUI 編集
- トラックボール (PMW3610) のスクロール量・軸反転・自動マウスレイヤーなど **Runtime Input Processor 経由での動的設定**
- バッテリ履歴の閲覧
- BLE プロファイル管理 / Settings RPC

を Web から行えるようにした拡張版です。

## キーマップ

![moNa2 keymap](keymap-drawer/mona2.svg)

[keymap-drawer YAML](keymap-drawer/mona2.yaml) / [SVGを開く](keymap-drawer/mona2.svg)

## 試作キーマップ（12レイヤー）

- Space 長押し: NAV（LT_SAFE）、Delete 長押し: SYM（LT_SAFE）、Backspace 長押し: NUM（LT_SAFE）。Esc と Enter は単独キー。roBaish の親指レイヤー位置を比較する試作配置。
- 左手ホーム段中央（ロータリーエンコーダー押下）: 中クリック、右手ホーム段中央: FN（WIN/MAC に応じて FN_W/FN_M）、右手ホーム段右端: コロン（短押し）／SCROLL（長押し、LT_SAFE）、左手3段目中央: CONFIG。FN は直接長押しで有効化（従来の NAV 経由でも可）。右手の I/O/P に音量−/音量＋/ミュート、K/L/右端に前曲/再生停止/次曲を配置。セミコロンは SYM から入力。
- SYM は日本語 JIS 配列のホスト向け。記号の位置は維持し、US と異なる20記号の HID キーコードを JIS 用に変換。描画は意図した記号を表示する（バックスラッシュは International 1、パイプは Shift + International 3）。
- MOUSE (Layer 2) はオートマウス。NUM/SYM/NAV より優先順位を低く設定。J/K は左/右クリック、L は透過（通常の L 入力）。
- CONFIG では Y/U が BLE 0/1 + WIN/MAC 切替、A/S が OS レイヤーのみ切替。Q+T でブートローダー、Z+B で BLE 全消去。選択中の BLE 接続情報の消去は右手最下段右端（4,12）。
- ファームウェア更新前に既存の DYA 設定をバックアップし、レイヤー ID やトラックボール設定が古いままの場合は Studio 側で調整または設定初期化すること。

## DYA Studio の使い方

1. 本リポジトリをビルドし、生成された `mona2_r-...uf2`（中央側＝右手）と `mona2_l-...uf2`（周辺側＝左手）をそれぞれの XIAO BLE に書き込みます。
2. 中央側（右手）を **USB ケーブル** で PC に接続します。
3. Chrome / Edge などの WebUSB 対応ブラウザで **[https://studio.dya.cormoran.works/](https://studio.dya.cormoran.works/)** を開きます。
4. 左手の3段目中央キーを押して `CONFIG` (Layer 10) を有効にし、右手ホーム段の一番右に配置した **`&studio_unlock`** キーを押してアンロック。
5. DYA Studio 側で「Connect」を押し、USB デバイスとして mona2 を選択。
6. キーマップ／トラックボール設定／バッテリ履歴を編集できます。

### このリポジトリで対応済みの内容

| 対応項目 | ファイル / 箇所 |
| --- | --- |
| ZMK 本体を cormoran さんの fork (`v0.3-branch+dya`) に切替 | `config/west.yml` |
| DYA Studio モジュール 4 本を west.yml に追加 (ble-management / battery-history / settings-rpc / runtime-input-processor) | `config/west.yml` |
| Studio 系 CONFIG (`CONFIG_ZMK_STUDIO`, `CONFIG_ZMK_BLE_MANAGEMENT`, `CONFIG_ZMK_BATTERY_HISTORY`, `CONFIG_ZMK_SETTINGS_RPC`, `CONFIG_ZMK_RUNTIME_INPUT_PROCESSOR`, `CONFIG_ZMK_RUNTIME_INPUT_PROCESSOR_STUDIO_RPC`) | `config/mona2_r.conf` |
| トラックボール処理を Runtime Input Processor に置換 | `boards/shields/mona2/mona2.dtsi`, `mona2_r.overlay` |
| `&studio_unlock` を `CONFIG` レイヤー右端に配置 | `config/mona2.keymap` |
| 全レイヤーに `display-name` を設定 (DYA Studio 上で `WIN / MAC / MOUSE / NUM / SYM / NAV_W / NAV_M / SCROLL / FN_W / FN_M / CONFIG / FREE` と表示) | `config/mona2.keymap` |
| `studio-rpc-usb-uart` snippet (中央側) | `build.yaml` |

> **Note:**
> - DYA Studio で行った変更は **中央側 (右手) の Flash** に保存されます。初期化したい場合は `settings_reset` ファームウェアを書き込んでください。
> - **`v0.3-branch+dya` / 各 DYA module の revision・CONFIG 名は調査ベースの値**です。ビルドが通らない場合は、おぐ さんの記事 [DYA Studioを導入してみるぞ！moNa2編](https://note.com/heace/n/nf06b797ffa79) を参照して、各 revision/CONFIG 名を最新版に合わせてください。

---

## トラックボール (COROPIT) を使用する場合

COROPITを使用する方は以下のようにコードを編集してください。

mona2_r.overlay

修正前
```
  trackball_central: trackball_central@0 {
        status = "okay";
        compatible = "pixart,pmw3610";  //トラボセンサ用のドライバとバインド
        reg = <0>;
        spi-max-frequency = <2000000>;
        irq-gpios = <&gpio0 2 (GPIO_ACTIVE_LOW | GPIO_PULL_UP)>; //P0.02を指定(MOTION)
        cpi = <600>;
        //swap-xy;
        //invert-x; //COROPIT版ではコメントアウトを外す
        //invert-y; //COROPIT版ではコメントアウトを外す
        evt-type = <INPUT_EV_REL>;
        x-input-code = <INPUT_REL_X>;
        y-input-code = <INPUT_REL_Y>;
    };
};

```
**修正後**
```
  trackball_central: trackball_central@0 {
        status = "okay";
        compatible = "pixart,pmw3610";  //トラボセンサ用のドライバとバインド
        reg = <0>;
        spi-max-frequency = <2000000>;
        irq-gpios = <&gpio0 2 (GPIO_ACTIVE_LOW | GPIO_PULL_UP)>; //P0.02を指定(MOTION)
        cpi = <600>;
        //swap-xy;
        invert-x; //COROPIT版ではコメントアウトを外す
        invert-y; //COROPIT版ではコメントアウトを外す
        evt-type = <INPUT_EV_REL>;
        x-input-code = <INPUT_REL_X>;
        y-input-code = <INPUT_REL_Y>;
    };
};

```
