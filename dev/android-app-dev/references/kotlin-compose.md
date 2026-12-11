# Native Android (Kotlin + Jetpack Compose) Guide

## 1. プロジェクト構成の確認ポイント

作業前に以下を確認し、採用されているライブラリ・SDK バージョンを把握する。

- `gradle/libs.versions.toml`（Version Catalog）
- `app/build.gradle.kts`（`compileSdk`, `minSdk`, `targetSdk`, `composeOptions` / Compose Compiler plugin）
- `AndroidManifest.xml`（権限、`exported` 属性、テーマ、エントリ Activity）

## 2. アーキテクチャ・実装指針

- **UI 層**: Jetpack Compose + Material 3 (`androidx.compose.material3`) を優先する。XML レイアウトの新規追加は既存画面との整合が必要な場合のみ行う。
- **状態管理 (UDF)**: `ViewModel` + `StateFlow`（`collectAsStateWithLifecycle()`）で単方向データフローを維持する。Composable 内にビジネスロジックや直接の Repository 呼び出しを書かない。
- **非同期処理**: Kotlin Coroutines（`viewModelScope`, `Dispatchers.IO`）を使用する。`GlobalScope` は禁止。
- **リソース・文言**: UI 文字列はハードコードせず `res/values/strings.xml`（および多言語時は `values-ja/` 等）に定義する。

## 3. ビルド・テスト・Lint コマンド（Windows / PowerShell）

出力が長くなるため、ログファイルへリダイレクトし終了コードと末尾を確認する。

```powershell
$LOG = "$env:TEMP\gradle_build.log"
.\gradlew.bat testDebugUnitTest lintDebug assembleDebug --console=plain *> $LOG
"exit=$LASTEXITCODE"
if ($LASTEXITCODE -ne 0) { Get-Content $LOG -Tail 60 }
```

### 主なタスク一覧

| 目的 | コマンド |
| :--- | :--- |
| プロジェクト初期化 / キャッシュクリア | `.\gradlew.bat clean --console=plain` |
| Unit Test 実行 | `.\gradlew.bat testDebugUnitTest --console=plain` |
| 特定テストクラスのみ実行 | `.\gradlew.bat testDebugUnitTest --tests "com.example.MyViewModelTest"` |
| Android Lint 実行 | `.\gradlew.bat lintDebug --console=plain` |
| ktlint / detekt（導入済みの場合） | `.\gradlew.bat ktlintCheck detekt --console=plain` |
| デバッグ APK ビルド | `.\gradlew.bat assembleDebug --console=plain` |
| 接続デバイスへインストール | `.\gradlew.bat installDebug --console=plain` |

## 4. トラブルシューティング

- **`Unsupported class file major version` / JDK 不一致**: `.\gradlew.bat -v` で Gradle が参照している JVM を確認し、`JAVA_HOME` を Android Studio 同梱の JBR（JDK 17 / 21）に合わせる。
- **Compose プレビューや依存衝突**: `androidx.compose:compose-bom` を使用して Compose ライブラリ群のバージョンを揃える。
- **Windows パス長制限**: ビルドキャッシュが深くなり失敗する場合は、`gradle.properties` やプロジェクト配置を浅いパス（例: `C:\dev\...`）にする。
