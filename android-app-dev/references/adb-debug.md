# ADB & Emulator Debug Guide (Windows / PowerShell)

## 1. 接続デバイス・エミュレータの確認

```powershell
adb devices -l
```

`unauthorized` と表示される場合は、実機画面に表示された USB デバッグ許可ダイアログを承認する。

### エミュレータ一覧と起動

```powershell
# AVD 一覧を確認
emulator -list-avds

# エージェント側での自動検証用（CLI 実行環境では非表示ウィンドウになる点に注意）
& "$env:LOCALAPPDATA\Android\Sdk\emulator\emulator.exe" -avd Pixel_8_API_35 -no-audio
adb wait-for-device
```

- **ユーザーが画面を操作する場合**: エージェントの `run_command` 経由では GUI ウィンドウが表示されない（`MainWindowHandle = 0`）ため、ユーザー自身の PowerShell または `Win + R` から直接 `emulator.exe -avd <AVD名>` を起動してもらう。
- **Android 15（API 35）等で戻る・ホームボタンが見当たらない場合**: 初期値がジェスチャーナビゲーション（`navigation_mode = 2`）のため、画面下部に 3 ボタン（戻る/ホーム/履歴）を出したい場合はエミュレータ内「設定」→「システム」→「ナビゲーション モード」→「3ボタン ナビゲーション」へ切り替える（または `adb shell cmd overlay enable com.android.internal.systemui.navbar.threebutton`）。

## 2. アプリのインストール・起動・初期化

```powershell
# 上書きインストール
adb install -r app\build\outputs\apk\debug\app-debug.apk

# パッケージのアプリデータ・キャッシュをクリア
adb shell pm clear <applicationId>

# メイン Activity を起動
adb shell monkey -p <applicationId> -c android.intent.category.LAUNCHER 1

# アンインストール
adb uninstall <applicationId>
```

複数デバイス接続時は `-s <serial>` を付与する（例: `adb -s emulator-5554 install -r ...`）。

## 3. Logcat によるログ調査

**無制限の `adb logcat` ストリーム実行は禁止**（ハング・コンテキスト溢れ防止）。必ず `-d`（ダンプして終了）とフィルタを使う。

```powershell
# 特定パッケージの最新ログ（エラー・警告中心）をファイルへ保存して末尾を読む
$LOG = "$env:TEMP\adb_logcat.log"
$appPid = (adb shell pidof -s <applicationId>).Trim()
if ($appPid) {
    adb logcat -d --pid=$appPid *:W *> $LOG
} else {
    adb logcat -d -t 200 *:E *> $LOG
}
Get-Content $LOG -Tail 60
```

ログを一度リセットしてから再現テストをする場合:

```powershell
adb logcat -c
```

## 4. ネットワーク・ポートフォワーディング

実機やエミュレータから開発 PC 上のローカルサーバー（例: ポート `8080`）へアクセスする場合:

```powershell
adb reverse tcp:8080 tcp:8080
```

解除する場合:

```powershell
adb reverse --remove tcp:8080
```
