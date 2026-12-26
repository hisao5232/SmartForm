'use client';

import { useState, useEffect, useCallback, useRef } from 'react';
import { useRouter } from 'next/navigation';
import { useAuth } from '@/lib/AuthProvider';
import Header from '@/app/components/Header';

interface UploadHistoryItem {
  id: string;
  filename: string;
  user_name?: string;
  uploaded_at?: string;
  status: string;
  detected_company_name?: string;
  retry_count?: number;
  error?: string;
  extracted_data?: {
    receipt_no?: string;
    machine_name?: string;
    management_no?: string;
  };
}

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL ||
  'https://smartform-backend-lvsgl2wxtq-an.a.run.app';

const statusLabels: Record<string, string> = {
  queued: '待機中',
  processing: '処理中',
  retrying: '再試行中',
  completed: '完了',
  needs_review: '確認待ち',
  failed: '失敗',
};

const statusColors: Record<string, string> = {
  queued: 'bg-slate-100 text-slate-700',
  processing: 'bg-blue-100 text-blue-700',
  retrying: 'bg-amber-100 text-amber-700',
  completed: 'bg-green-100 text-green-700',
  needs_review: 'bg-amber-100 text-amber-800',
  failed: 'bg-red-100 text-red-700',
};

export default function HistoryPage() {
  const router = useRouter();
  const { user, loading: authLoading, mfaVerified } = useAuth();

  const [items, setItems] = useState<UploadHistoryItem[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [hasMore, setHasMore] = useState(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadingRef = useRef(false);
  const sentinelRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!authLoading && (!user || !mfaVerified)) {
      router.replace('/login');
    }
  }, [user, authLoading, mfaVerified, router]);

  const loadHistory = useCallback(async (reset = false) => {
    if (!user || !mfaVerified || loadingRef.current) return;

    loadingRef.current = true;
    setLoading(true);
    setError(null);

    try {
      const idToken = await user.getIdToken();

      const params = new URLSearchParams({
        limit: '10',
      });

      if (!reset && cursor) {
        params.set('cursor', cursor);
      }

      const res = await fetch(
        `${API_BASE_URL}/api/v1/ocr/upload-history?${params.toString()}`,
        {
          headers: {
            Authorization: `Bearer ${idToken}`,
          },
        }
      );

      if (!res.ok) {
        throw new Error('履歴の取得に失敗しました。');
      }

      const data = await res.json();
      const newItems: UploadHistoryItem[] = data.items || [];

      setItems((prev) => {
        if (reset) return newItems;

        const existingIds = new Set(prev.map((item) => item.id));
        return [
          ...prev,
          ...newItems.filter((item) => !existingIds.has(item.id)),
        ];
      });

      setCursor(data.next_cursor || null);
      setHasMore(Boolean(data.next_cursor));
    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'エラーが発生しました。'
      );
    } finally {
      loadingRef.current = false;
      setLoading(false);
    }
  }, [user, mfaVerified, cursor]);

    useEffect(() => {
      if (!authLoading && user && mfaVerified) {
        loadHistory(true);
      }
      // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [authLoading, user, mfaVerified]);

  useEffect(() => {
    const target = sentinelRef.current;

    if (!target || !hasMore || loading) return;

    const observer = new IntersectionObserver(
      (entries) => {
        if (entries[0].isIntersecting) {
          loadHistory(false);
        }
      },
      { rootMargin: '200px' }
    );

    observer.observe(target);

    return () => observer.disconnect();
  }, [hasMore, loading, loadHistory]);

  const formatDate = (value?: string) => {
    if (!value) return '-';

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) return '-';

    return date.toLocaleString('ja-JP');
  };

  if (authLoading || !user || !mfaVerified) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50">
        <p className="text-slate-500">認証状態を確認中...</p>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-50">
      <Header />

      <main className="mx-auto max-w-7xl p-4 sm:p-6">
        <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-xl font-semibold text-slate-800">
              アップロード履歴
            </h2>
            <p className="mt-1 text-sm text-slate-500">
              全ユーザーのアップロード状況とOCR処理状況を確認できます。
            </p>
          </div>

          <button
            onClick={() => {
              setItems([]);
              setCursor(null);
              setHasMore(true);
              loadHistory(true);
            }}
            disabled={loading}
            className="rounded-lg border bg-white px-4 py-2 text-sm text-slate-700 hover:bg-slate-100 disabled:opacity-50"
          >
            更新
          </button>
        </div>

        {error && (
          <div className="mb-4 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
            {error}
            <button
              onClick={() => loadHistory(items.length === 0)}
              className="ml-3 underline"
            >
              再読み込み
            </button>
          </div>
        )}

        <div className="overflow-x-auto rounded-xl border bg-white shadow-sm">
          <table className="w-full min-w-[1100px] text-left text-sm">
            <thead className="bg-slate-100 text-slate-700">
              <tr>
                <th className="px-4 py-3">アップロード日時</th>
                <th className="px-4 py-3">ログインユーザー</th>
                <th className="px-4 py-3">ファイル名</th>
                <th className="px-4 py-3">検出会社名</th>
                <th className="px-4 py-3">報告書No</th>
                <th className="px-4 py-3">機械名</th>
                <th className="px-4 py-3">管理番号</th>
                <th className="px-4 py-3">ステータス</th>
                <th className="px-4 py-3">再試行回数</th>
              </tr>
            </thead>

            <tbody className="divide-y divide-slate-100">
              {items.map((item) => (
                <tr key={item.id} className="hover:bg-slate-50">
                  <td className="whitespace-nowrap px-4 py-3">
                    {formatDate(item.uploaded_at)}
                  </td>
                  <td className="px-4 py-3">
                    {item.user_name || '-'}
                  </td>
                  <td className="max-w-[220px] truncate px-4 py-3">
                    {item.filename}
                  </td>
                  <td className="px-4 py-3">
                    {item.detected_company_name || '-'}
                  </td>
                  <td className="px-4 py-3">
                    {item.extracted_data?.receipt_no || '-'}
                  </td>
                  <td className="px-4 py-3">
                    {item.extracted_data?.machine_name || '-'}
                  </td>
                  <td className="px-4 py-3">
                    {item.extracted_data?.management_no || '-'}
                  </td>
                  <td className="px-4 py-3">
                    <span
                      className={`inline-block whitespace-nowrap rounded-full px-3 py-1 text-xs font-medium ${
                        statusColors[item.status] ||
                        'bg-slate-100 text-slate-700'
                      }`}
                    >
                      {statusLabels[item.status] || item.status}
                    </span>
                  </td>
                  <td className="px-4 py-3">
                    {item.retry_count ?? 0} 回
                  </td>
                </tr>
              ))}

              {!loading && items.length === 0 && !error && (
                <tr>
                  <td
                    colSpan={8}
                    className="px-4 py-12 text-center text-slate-500"
                  >
                    アップロード履歴はありません。
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>

        <div ref={sentinelRef} className="py-6 text-center text-sm text-slate-500">
          {loading && '履歴を読み込み中...'}
          {!loading && hasMore && items.length > 0 && '下にスクロールすると次の10件を読み込みます。'}
          {!loading && !hasMore && items.length > 0 && 'すべての履歴を読み込みました。'}
        </div>
      </main>
    </div>
  );
}
