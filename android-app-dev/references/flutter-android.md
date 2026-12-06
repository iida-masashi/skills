# Flutter (Android Target) Guide

## 1. プロジェクト構成の確認ポイント

- `pubspec.yaml`: Flutter / Dart SDK 制約、主要パッケージ（状態管理、HTTP、ローカル DB 等）
- `android/app/build.gradle.kts` (または `build.gradle`): `namespace`, `compileSdk`, `minSdk`, `targetSdk`, `ndkVersion`
- `android/settings.gradle.kts`: AGP (Android Gradle Plugin) と Kotlin Gradle Plugin のバージョン

## 2. 環境診断

```powershell
flutter doctor -v
```

Android 関連のチェック（Android toolchain / Android Studio / Connected device）に `[X]` や `[!]` がある場合は、ビルド前に解消する（例: `flutter doctor --android-licenses`）。

## 3. 開発・検証コマンド（Windows / PowerShell）

コード変更後は `flutter analyze` と `flutter test` を必須の検証ゲートとする。

```powershell
$LOG = "$env:TEMP\flutter_check.log"
flutter pub get *> $LOG; flutter analyze *>> $LOG; flutter test *>> $LOG
"exit=$LASTEXITCODE"
if ($LASTEXITCODE -ne 0) { Get-Content $LOG -Tail 60 }
```

### 主なコマンド一覧

| 目的 | コマンド |
| :--- | :--- |
| 依存解決 | `flutter pub get` |
| コード生成（freezed / build_runner 等） | `dart run build_runner build --delete-conflicting-outputs` |
| 静的解析 | `flutter analyze` |
| フォーマット確認・整形 | `dart format --output=none --set-exit-if-changed .` |
| テスト実行 | `flutter test` |
| Android デバッグビルド | `flutter build apk --debug` |
| 接続デバイスへ実行 | `flutter run -d <device_id>` |

## 4. トラブルシューティング

- **Gradle / AGP / JDK バージョン不整合**: `flutter` アップグレード後に `android/settings.gradle.kts` の AGP・Kotlin バージョンが古いと失敗することがある。`android/gradlew.bat --version` で JDK を確認する。
- **依存キャッシュ破損時**: `flutter clean; flutter pub get` を実行してから再ビルドする。
- **実機デバッグ時のローカル API 接続**: Android エミュレータからホスト PC の `localhost` に接続する場合は `10.0.2.2` を使用するか、`adb reverse` を利用する。
