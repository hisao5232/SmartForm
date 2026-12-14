SmartForm

手書きの作業報告書・整備報告書などをPDFからOCRで読み取り、抽出したデータをデータベースに保存・検索・管理するWebアプリケーションです。

Google Gemini APIによるOCR・データ抽出を利用し、帳票データのデジタル化と業務効率化を目指しています。

主な機能

- PDFファイルのアップロード
- Google Gemini APIによるOCR・項目抽出
- OCR結果のデータベース保存
- 帳票データの検索

- OCR結果の確認・編集・削除
- 特自検（特定自主検査）の有無の判定・検索
- Firebase Authenticationによるユーザー認証
- TOTPによる多要素認証

システム構成

全体構成図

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
        DB[("Firestore<br/>帳票データ")]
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
    BACK --> FRONT

処理の流れ

1. 利用者がフロントエンドからログインする。
2. PDFファイルをアップロードする。
3. FastAPIがPDFをGoogle Cloud Storageに保存する。
4. Cloud TasksにOCR処理を登録する。
5. Cloud Tasksがバックエンドの処理用APIを呼び出す。
6. FastAPIがGemini APIにPDFの読み取り・データ抽出を依頼する。
7. OCR結果を補正・整形する。
8. 抽出したデータをFirestoreに保存する。
9. フロントエンドから帳票データを検索・確認・編集する。

技術スタック

分類| 技術・サービス| 用途
フロントエンド| Next.js| Webアプリケーション
UIライブラリ| React| UI構築
言語| TypeScript| フロントエンド開発
CSS| Tailwind CSS| 画面デザイン
バックエンド| Python / FastAPI| API・業務処理
データ検証| Pydantic| データ形式の検証
データベース| Google Cloud Firestore| OCR結果・帳票データの保存
ファイルストレージ| Google Cloud Storage| PDFファイルの保存
非同期処理| Google Cloud Tasks| OCR処理のキューイング
AI・OCR| Google Gemini API| 文字認識・項目抽出
認証| Firebase Authentication / Identity Platform| ログイン・多要素認証
フロントエンド公開| Cloudflare Pages| Webサイトの配信
バックエンド実行環境| Google Cloud Run| FastAPIの実行
秘密情報管理| Google Secret Manager| APIキーなどの管理

データベースについて

SmartFormでは、SQLデータベース（MySQL・PostgreSQLなど）は使用していません。

Google Cloud FirestoreというNoSQLデータベースを使用しています。

- Firestore：OCRで抽出した帳票データを保存
- Cloud Storage：アップロードされたPDFファイルを保存

データベースとファイルストレージを分離して管理しています。

ディレクトリ構成

SmartForm/
├── frontend/                  # フロントエンド
│   ├── app/
│   │   ├── components/         # UIコンポーネント
│   │   ├── login/              # ログイン画面
│   │   ├── search/             # 検索画面
│   │   ├── upload/             # アップロード画面
│   │   ├── layout.tsx
│   │   └── page.tsx
│   ├── lib/
│   │   ├── AuthProvider.tsx    # 認証状態管理
│   │   └── firebase.ts         # Firebase設定
│   ├── package.json
│   └── next.config.ts
│
├── backend/                   # バックエンド
│   ├── app/
│   │   ├── routers/
│   │   │   └── ocr.py          # OCR関連API
│   │   ├── schemas/
│   │   │   └── ocr_schema.py   # データ形式の定義
│   │   ├── services/
│   │   │   ├── firestore_service.py  # Firestore操作
│   │   │   ├── gcs_service.py        # Cloud Storage操作
│   │   │   ├── gemini_service.py     # Gemini API連携
│   │   │   ├── tasks_service.py      # Cloud Tasks連携
│   │   │   ├── ocr_normalizers.py    # OCR結果の補正
│   │   │   ├── ocr_prompt.py         # OCR用プロンプト
│   │   │   └── master_data.py       # マスターデータ関連
│   │   ├── config.py
│   │   ├── exceptions.py
│   │   ├── firebase_auth.py   # 認証トークン検証
│   │   ├── task_auth.py       # Cloud Tasks認証
│   │   └── main.py            # FastAPIエントリーポイント
│   ├── tests/                 # バックエンドテスト
│   ├── Dockerfile
│   └── requirements.txt
│
└── README.md

バージョン・開発環境

フロントエンド

- Next.js 16.3.5
- React 19.2.8
- TypeScript 5系
- Tailwind CSS 4系
- Firebase JavaScript SDK 13系

バックエンド

- Python
- FastAPI 0.141.1
- Pydantic 2.13.5
- Google Cloud Firestore SDK 2.31.0
- Google Cloud Storage SDK 3.14.1
- Google Cloud Tasks SDK 2.24.0
- Google Gen AI SDK 2.25.0

※Pythonのバージョンは実行環境の設定を参照してください。

ローカル開発環境の起動

1. フロントエンド

cd frontend

# パッケージインストール
npm install

# 開発サーバー起動
npm run dev

ブラウザで以下にアクセスします。

"http://localhost:3000"

リモート環境からアクセスする場合：

npm run dev -- -H 0.0.0.0 -p 3000

2. バックエンド

cd backend

# Python仮想環境作成
python3 -m venv .venv

# 仮想環境有効化
source .venv/bin/activate

# パッケージインストール
pip install -r requirements.txt

# FastAPI起動
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

APIドキュメント：

"http://localhost:8000/docs"

※バックエンドの起動には、Firebase認証、Google Cloud、Gemini APIなどの環境設定が必要です。

デプロイ環境

対象| サービス
フロントエンド| Cloudflare Pages
バックエンド| Google Cloud Run
データベース| Google Cloud Firestore
PDF保存| Google Cloud Storage
非同期処理| Google Cloud Tasks
認証| Firebase Authentication
AI処理| Google Gemini API

セキュリティ・設定情報

APIキー、認証情報、秘密鍵、個人情報などはGitリポジトリに登録しないでください。

- 環境変数は ".env" などで管理する
- ".env" や秘密情報を含むファイルはGit管理対象外にする
- Gemini APIキーなどはGoogle Secret Managerで管理する
- バックエンドAPIではFirebase IDトークンを検証する
- OCR処理用APIではCloud Tasksからのリクエストを検証する

テスト

バックエンドのテストコードは "backend/tests/" に配置しています。

- 例外処理
- Gemini API関連
- OCRリトライ処理
- 特自検判定・検索処理

---

SmartFormは、手書き帳票のデジタル化と検索・管理の効率化を目的として開発しています。
