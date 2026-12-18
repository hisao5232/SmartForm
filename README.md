# SmartForm

手書きの作業報告書・整備報告書などをPDFからOCRで読み取り、抽出したデータをデータベースに保存・検索・管理するWebアプリケーションです。

Google Gemini APIによるOCR・データ抽出を利用し、帳票データのデジタル化と業務効率化を目指しています。

## 主な機能

### 帳票のアップロード・OCR処理
- PDFファイルのアップロード
- Google Gemini APIによるOCR・項目抽出
- OCR結果の補正・整形
- OCR結果のFirestoreへの保存
- Cloud Tasksによる非同期OCR処理
- OCR処理失敗時のリトライ
- アップロード履歴の確認

### 帳票データの管理
- 帳票データの検索
- OCR結果の確認・編集・削除
- 特自検（特定自主検査）の有無の判定・検索
- 顧客区分による検索
- 修理場所による検索
- 機械分類や担当者による検索

### 分析機能（Analytics）
帳票データを条件別に集計・分析できます。

- 期間指定
- 機械分類による絞り込み（重機・小物・車両）
- 担当者による絞り込み
- 顧客区分による絞り込み
- 修理場所による絞り込み
- 特自検の有無による絞り込み
- 機械分類別・担当者別の集計
- グラフ・一覧による集計結果の表示

### アップロード履歴
- アップロード日時の確認
- 帳票番号・機械名・管理番号の確認
- OCR処理状態の確認
- リトライ状態の確認
- 過去のアップロード履歴の参照

### 認証・セキュリティ
- Firebase Authenticationによるユーザー認証
- TOTPによる多要素認証
- Firebase IDトークンによるAPI認証
- Cloud Tasksからのリクエスト認証

## システム構成

### 全体構成図

```mermaid
flowchart TD
    USER["利用者（ブラウザ）"]

    subgraph CLOUDFLARE["Cloudflare"]
        FRONT["Cloudflare Pages<br/>Next.js フロントエンド"]
    end

    subgraph FIREBASE["Firebase / Identity Platform"]
        AUTH["Firebase Authentication<br/>メール認証・TOTP"]
    end

    subgraph GCP["Google Cloud"]
        BACK["Cloud Run<br/>FastAPI バックエンド"]
        TASK["Cloud Tasks<br/>OCR処理キュー"]
        STORAGE["Cloud Storage<br/>PDF一時保存"]
        DB[("Firestore<br/>帳票データ・アップロード履歴")]
        SECRET["Secret Manager<br/>APIキー・マスターデータ"]
        GEMINI["Gemini API<br/>OCR・データ抽出"]
    end

    USER --> FRONT
    FRONT --> AUTH
    FRONT -->|"APIリクエスト"| BACK
    BACK -->|"PDF保存"| STORAGE
    BACK -->|"タスク登録"| TASK
    TASK -->|"OCR処理依頼"| BACK
    BACK -->|"PDF読み込み"| STORAGE
    BACK --> GEMINI
    GEMINI --> BACK
    BACK --> DB
    DB --> BACK
    BACK --> SECRET
    BACK --> FRONT
```

### 処理の流れ

1. 利用者がフロントエンドからログインする。
2. Firebase Authenticationで認証し、TOTPによる多要素認証を行う。
3. PDFファイルをアップロードする。
4. FastAPIがPDFをGoogle Cloud Storageに一時保存する。
5. Cloud TasksにOCR処理タスクを登録する。
6. Cloud Tasksがバックエンドの処理用APIを呼び出す。
7. FastAPIがPDFを読み込み、Gemini APIに文字認識・データ抽出を依頼する。
8. OCR結果を補正・整形する。
9. 抽出したデータをFirestoreに保存する。
10. フロントエンドから帳票データを検索・確認・編集・削除する。
11. アップロード履歴やAnalytics画面から処理状況・集計結果を確認する。

## 技術スタック

| 分類 | 技術・サービス | 用途 |
|---|---|---|
| フロントエンド | Next.js | Webアプリケーション |
| UIライブラリ | React | UI構築 |
| 言語 | TypeScript | フロントエンド開発 |
| CSS | Tailwind CSS | 画面デザイン |
| グラフ | Recharts | Analyticsのグラフ表示 |
| バックエンド | Python / FastAPI | API・業務処理 |
| データ検証 | Pydantic | データ形式の検証 |
| データベース | Google Cloud Firestore | OCR結果・帳票データ・履歴の保存 |
| ファイルストレージ | Google Cloud Storage | PDFファイルの一時保存 |
| 非同期処理 | Google Cloud Tasks | OCR処理のキューイング・リトライ |
| AI・OCR | Google Gemini API | 文字認識・項目抽出 |
| 認証 | Firebase Authentication / Identity Platform | ログイン・多要素認証 |
| フロントエンド公開 | Cloudflare Pages | Webサイトの配信 |
| バックエンド実行環境 | Google Cloud Run | FastAPIの実行 |
| 秘密情報管理 | Google Secret Manager | APIキー・マスターデータの管理 |

## データベース・ストレージについて

SmartFormでは、SQLデータベース（MySQL・PostgreSQLなど）は使用していません。

Google Cloud FirestoreというNoSQLデータベースを使用しています。

- **Firestore**：OCRで抽出した帳票データ、アップロード履歴、処理状態などを保存
- **Cloud Storage**：アップロードされたPDFファイルを一時保存
- **Secret Manager**：Gemini APIキーや機械・担当者マスターデータなどを管理

データベースとファイルストレージを分離して管理しています。

PDF一時保存用のCloud Storageバケットにはライフサイクルルールを設定し、一時ファイルを一定期間後に自動削除する構成にしています。

## ディレクトリ構成

```text
SmartForm/
├── frontend/                       # フロントエンド
│   ├── app/
│   │   ├── components/              # 共通UIコンポーネント
│   │   ├── login/                   # ログイン画面
│   │   ├── upload/                  # アップロード画面
│   │   ├── search/                  # 帳票検索画面
│   │   ├── history/                 # アップロード履歴画面
│   │   ├── analytics/               # 分析画面
│   │   ├── layout.tsx
│   │   └── page.tsx                 # ホーム画面
│   ├── lib/
│   │   ├── AuthProvider.tsx         # 認証状態管理
│   │   └── firebase.ts              # Firebase設定
│   ├── package.json
│   └── next.config.ts
│
├── backend/                        # バックエンド
│   ├── app/
│   │   ├── routers/
│   │   │   └── ocr.py               # OCR・検索・分析関連API
│   │   ├── schemas/
│   │   │   └── ocr_schema.py        # データ形式の定義
│   │   ├── services/
│   │   │   ├── firestore_service.py # Firestore操作
│   │   │   ├── gcs_service.py       # Cloud Storage操作
│   │   │   ├── gemini_service.py    # Gemini API連携
│   │   │   ├── tasks_service.py     # Cloud Tasks連携
│   │   │   ├── ocr_normalizers.py   # OCR結果の補正
│   │   │   ├── ocr_prompt.py        # OCR用プロンプト
│   │   │   └── master_data.py       # マスターデータ関連
│   │   ├── config.py
│   │   ├── exceptions.py
│   │   ├── firebase_auth.py         # Firebase認証トークン検証
│   │   ├── task_auth.py             # Cloud Tasks認証
│   │   └── main.py                  # FastAPIエントリーポイント
│   ├── tests/                       # バックエンドテスト
│   ├── Dockerfile
│   └── requirements.txt
│
└── README.md
```

## バージョン・開発環境

### フロントエンド

- Next.js 16.5.3
- React 19.2.8
- TypeScript 5系
- Tailwind CSS 4系
- Firebase JavaScript SDK 13系

### バックエンド

- Python 3.11（Docker実行環境）
- FastAPI 0.141.1
- Pydantic 2.13.5
- Google Cloud Firestore SDK 2.31.0
- Google Cloud Storage SDK 3.14.1
- Google Cloud Tasks SDK 2.24.0
- Google Gen AI SDK 2.25.0

※各パッケージの正確なバージョンは、各ディレクトリの設定ファイルを参照してください。

## ローカル開発環境の起動

### 1. フロントエンド

```bash
cd frontend

# パッケージインストール
npm install

# 開発サーバー起動
npm run dev
```

ブラウザで以下にアクセスします。

```text
http://localhost:3000
```

リモート環境からアクセスする場合：

```bash
npm run dev -- -H 0.0.0.0 -p 3000
```

### 2. バックエンド

```bash
cd backend

# Python仮想環境作成
python3 -m venv .venv

# 仮想環境有効化
source .venv/bin/activate

# パッケージインストール
pip install -r requirements.txt

# FastAPI起動
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

APIドキュメント：

```text
http://localhost:8000/docs
```

※バックエンドの起動には、Firebase認証、Google Cloud、Gemini APIなどの環境設定が必要です。

## デプロイ環境

| 対象 | サービス |
|---|---|
| フロントエンド | Cloudflare Pages |
| バックエンド | Google Cloud Run |
| データベース | Google Cloud Firestore |
| PDF保存 | Google Cloud Storage |
| 非同期処理 | Google Cloud Tasks |
| 認証 | Firebase Authentication |
| AI処理 | Google Gemini API |
| 秘密情報管理 | Google Secret Manager |

## セキュリティ・設定情報

APIキー、認証情報、秘密鍵、個人情報などはGitリポジトリに登録しないでください。

- 環境変数は `.env` などで管理する
- `.env` や秘密情報を含むファイルはGit管理対象外にする
- Gemini APIキーなどはGoogle Secret Managerで管理する
- 機械・担当者マスターデータもSecret Managerで管理する
- バックエンドAPIではFirebase IDトークンを検証する
- TOTPによる多要素認証を利用する
- OCR処理用APIではCloud Tasksからのリクエストを検証する
- PDF一時保存用バケットにはライフサイクルルールを設定する

## テスト

バックエンドのテストコードは `backend/tests/` に配置しています。

主なテスト対象：

- OCR処理・例外処理
- Gemini API関連
- OCRリトライ処理
- Firestoreへの保存・検索
- 特自検判定・検索処理
- Analytics集計処理
- Analytics APIの入力検証
- 担当者マスター取得API

Analytics機能追加時点で、バックエンドテスト39件の成功を確認しています。

## 今後の開発について

SmartFormは、手書き帳票のデジタル化と検索・管理の効率化を目的として開発しています。

今後もOCR精度の改善、データ検索・分析機能の拡充、業務に合わせた機能改善を進めていきます。
