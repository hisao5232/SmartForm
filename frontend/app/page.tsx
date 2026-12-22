
'use client';

import { useEffect } from 'react';
import { useRouter } from 'next/navigation';
import { useAuth } from '@/lib/AuthProvider';
import Header from '@/app/components/Header';
import ActionCard from '@/app/components/ActionCard';

export default function HomePage() {
  const { user, loading, mfaVerified } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (!loading && (!user || !mfaVerified)) {
      router.replace('/login');
    }
  }, [user, loading, mfaVerified, router]);

  if (loading || !user || !mfaVerified) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50">
        <p className="text-slate-500">認証状態を確認中...</p>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-50">
      <Header />

      <main className="mx-auto max-w-6xl p-6">
        <div className="rounded-xl border bg-white p-6 shadow-sm">
          <h2 className="text-lg font-semibold text-slate-800">
            ダッシュボード
          </h2>
          <p className="mt-2 text-sm text-slate-600">
            SmartFormへようこそ。手書き報告書のOCR読み取りおよびデータベース検索を開始できます。
          </p>

          <div className="mt-6 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <ActionCard
              title="📄 報告書アップロード (OCR)"
              description="手書き報告書の画像・PDFをアップロードしてテキスト化します。"
              href="/upload"
            />
            <ActionCard
              title="🔍 データベース検索"
              description="蓄積された過去の報告書データから検索・閲覧できます。"
              href="/search"
            />
            <ActionCard
              title="📋 アップロード履歴"
              description="全ユーザーのアップロード状況、OCR処理状態、再試行状況を確認できます。"
              href="/history"
            />
            <ActionCard
              title="📊 分析"
              description="機械分類ごとの作業者別報告書件数と構成比を確認できます。"
              href="/analytics"
            />
            <ActionCard
              title="📈 詳細集計"
              description="作業者別の作業時間や仕入先別の部品購入金額を集計できます。"
              href="/detailed-analytics"
            />
          </div>
        </div>
      </main>
    </div>
  );
}
