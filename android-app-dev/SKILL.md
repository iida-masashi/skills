---
name: android-app-dev
description: >-
  End-to-end Android application development workflow supporting both native
  Kotlin/Jetpack Compose (Gradle) and Flutter projects on Windows/PowerShell.
  Use when creating, building, debugging, testing, linting, running on an
  emulator/device via adb, or preparing a signed release (AAB/APK) for an
  Android app.
---

# Android App Development Skill

Kotlin + Jetpack Compose（ネイティブ）および Flutter（クロスプラットフォーム）の双方に対応した Android アプリ開発ワークフロー。

## 1. プロジェクト種別の判定（最初に行う）

作業開始時にルートディレクトリを確認し、対象プロジェクトの種別を判定する。

| 判定ファイル | 種別 | 参照ドキュメント |
| :--- | :--- | :--- |
| `build.gradle.kts` / `build.gradle` + `app/` | ネイティブ Android (Kotlin / Compose) | [kotlin-compose.md](./references/kotlin-compose.md) |
| `pubspec.yaml` + `android/` | Flutter (Android ターゲット) | [flutter-android.md](./references/flutter-android.md) |

## 2. 環境診断

ツールチェイン（JDK / Android SDK / `adb` / `flutter` / 接続デバイス）の確認が必要な場合は、以下の読み取り専用スクリプトを実行する。

- [check_android_env.ps1](./scripts/check_android_env.ps1)

```powershell
powershell -ExecutionPolicy Bypass -File "C:\Users\iidam\.gemini\skills\android-app-dev\scripts\check_android_env.ps1"
```

## 3. Windows / PowerShell 実行ルール

- コマンド連結に `&&` / `||` は使わず `;` を使う。
- Gradle 実行は `.\gradlew.bat` を使用する（`./gradlew` ではなく Windows バッチ）。
- ビルド・テストの長い出力はログファイルへリダイレクトし、終了コード（`$LASTEXITCODE`）と末尾・エラー周辺のみ確認する。
- スクリプトやコンソール出力に絵文字を使わない（`cp932` エンコーディングエラー防止）。

## 4. 開発・検証ワークフロー（Evaluator Gate）

コード変更後は、**必ず静的解析・テスト・デバッグビルドを通してから完了**とする。

### ネイティブ Android (Gradle)

1. Unit Test: `.\gradlew.bat testDebugUnitTest --console=plain`
2. Lint: `.\gradlew.bat lintDebug --console=plain`
3. ビルド確認: `.\gradlew.bat assembleDebug --console=plain`

詳細は [kotlin-compose.md](./references/kotlin-compose.md) を参照。

### Flutter

1. 静的解析: `flutter analyze`
2. テスト: `flutter test`
3. Android デバッグビルド: `flutter build apk --debug`

詳細は [flutter-android.md](./references/flutter-android.md) を参照。

## 5. デバッグ・実機/エミュレータ操作 (`adb`)

エミュレータ起動、APK インストール、`logcat` によるクラッシュ調査は [adb-debug.md](./references/adb-debug.md) を参照。

## 6. 署名・リリースビルド (AAB / Play Store)

署名鍵の取り扱い・`release` ビルド・公開前確認は [release-checklist.md](./references/release-checklist.md) を参照。

## 7. セキュリティ・秘匿情報ガードレール

- **Git 管理対象外を厳守**: `local.properties`、`*.jks`、`*.keystore`、`key.properties`、`google-services.json`（秘密鍵を含む設定ファイル）、`.env` をコミットしない。
- **署名パスワードを直書きしない**: `build.gradle.kts` にパスワードやエイリアスをハードコードせず、環境変数または `.gitignore` 済みの `key.properties` から読み込む。
- **AndroidManifest / Network Security**: 本番ビルドで `android:usesCleartextTraffic="true"` や `android:debuggable="true"` を残さない。
