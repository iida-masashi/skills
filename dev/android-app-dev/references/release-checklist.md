# Android Release & Signing Checklist

## 1. 署名鍵の管理（セキュリティ最優先）

- Keystore ファイル（`*.jks` / `*.keystore`）および `key.properties` は **絶対に Git にコミットしない**。
- 作業前に `.gitignore` に以下が含まれていることを確認する:
  ```gitignore
  *.jks
  *.keystore
  key.properties
  local.properties
  ```

### Keystore 新規作成（初回のみ・安全なローカル保管場所へ出力）

```powershell
keytool -genkey -v -keystore "$env:USERPROFILE\.android\release-key.jks" `
  -keyalg RSA -keysize 2048 -validity 10000 -alias upload
```

`android/key.properties`（またはプロジェクト直下の `key.properties`）の記述例:

```properties
storePassword=<STRONG_PASSWORD>
keyPassword=<STRONG_PASSWORD>
keyAlias=upload
storeFile=C:/Users/<USER>/.android/release-key.jks
```

## 2. リリースビルド (AAB)

Google Play へのアップロードは APK ではなく **Android App Bundle (`.aab`)** を使用する。

### ネイティブ Android (Gradle)

```powershell
$LOG = "$env:TEMP\gradle_release.log"
.\gradlew.bat bundleRelease --console=plain *> $LOG
"exit=$LASTEXITCODE"
if ($LASTEXITCODE -ne 0) { Get-Content $LOG -Tail 60 }
```

出力先: `app/build/outputs/bundle/release/app-release.aab`

### Flutter

```powershell
$LOG = "$env:TEMP\flutter_release.log"
flutter build appbundle --release *> $LOG
"exit=$LASTEXITCODE"
if ($LASTEXITCODE -ne 0) { Get-Content $LOG -Tail 60 }
```

出力先: `build/app/outputs/bundle/release/app-release.aab`

## 3. リリース前チェックリスト

- [ ] **バージョン更新**: `versionCode`（整数・単調増加）と `versionName` を更新したか
- [ ] **SDK バージョン**: Google Play の最新の `targetSdk` 要件を満たしているか
- [ ] **R8 / ProGuard 検証**: `isMinifyEnabled = true` のリリースビルドで、リフレクションや JSON シリアライズ（Gson / Moshi / kotlinx.serialization）がクラッシュしないか実機確認したか
- [ ] **デバッグ設定の排除**: `AndroidManifest.xml` に `android:debuggable="true"` や不要な `android:usesCleartextTraffic="true"` が残っていないか
- [ ] **不要権限の削除**: 開発中に追加した使わない `<uses-permission>` が残っていないか
- [ ] **秘密情報の排除**: API キー・署名パスワードがソースコードやリポジトリに含まれていないか
