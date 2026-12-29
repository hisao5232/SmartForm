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

interface ExternalCompany {
  id: string;
  name: string;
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
  const [previewItem, setPreviewItem] = useState<UploadHistoryItem | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [externalCompanies, setExternalCompanies] = useState<ExternalCompany[]>([]);
  const [companyError, setCompanyError] = useState<string | null>(null);
  const [selectedCompanyId, setSelectedCompanyId] = useState('');
  const [retryLoading, setRetryLoading] = useState(false);
  const [retryMessage, setRetryMessage] = useState<string | null>(null);
  const [retryError, setRetryError] = useState<string | null>(null);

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

  useEffect(() => {
    if (!previewItem || !user || !mfaVerified) {
      setPreviewUrl(null);
      setPreviewLoading(false);
      setPreviewError(null);
      return;
    }

    let cancelled = false;
    let objectUrl: string | null = null;

    const loadPreview = async () => {
      setPreviewLoading(true);
      setPreviewError(null);
      setPreviewUrl(null);

      try {
        const idToken = await user.getIdToken();
        const res = await fetch(
          `${API_BASE_URL}/api/v1/ocr/documents/${encodeURIComponent(previewItem.id)}/preview`,
          {
            headers: {
              Authorization: `Bearer ${idToken}`,
            },
          }
        );

        if (!res.ok) {
          throw new Error('PDFプレビューの取得に失敗しました。');
        }

        const blob = await res.blob();
        objectUrl = URL.createObjectURL(blob);

        if (!cancelled) {
          setPreviewUrl(objectUrl);
        } else {
          URL.revokeObjectURL(objectUrl);
        }
      } catch (err) {
        if (!cancelled) {
          setPreviewError(
            err instanceof Error
              ? err.message
              : 'PDFプレビューの取得に失敗しました。'
          );
        }
      } finally {
        if (!cancelled) {
          setPreviewLoading(false);
        }
      }
    };

    loadPreview();

    return () => {
      cancelled = true;
      if (objectUrl) {
        URL.revokeObjectURL(objectUrl);
      }
    };
  }, [previewItem, user, mfaVerified]);

  useEffect(() => {
    if (!previewItem || !user || !mfaVerified) {
      setExternalCompanies([]);
      setCompanyError(null);
      setSelectedCompanyId('');
      return;
    }

    let cancelled = false;

    const loadExternalCompanies = async () => {
      setCompanyError(null);
      setSelectedCompanyId('');

      try {
        const idToken = await user.getIdToken();
        const res = await fetch(
          `${API_BASE_URL}/api/v1/ocr/external-companies`,
          {
            headers: {
              Authorization: `Bearer ${idToken}`,
            },
          }
        );

        if (!res.ok) {
          throw new Error('外注先一覧の取得に失敗しました。');
        }

        const data = await res.json();

        if (!cancelled) {
          setExternalCompanies(data.companies || []);
        }
      } catch (err) {
        if (!cancelled) {
          setCompanyError(
            err instanceof Error
              ? err.message
              : '外注先一覧の取得に失敗しました。'
          );
        }
      }
    };

    loadExternalCompanies();

    return () => {
      cancelled = true;
    };
  }, [previewItem, user, mfaVerified]);

  const submitManualRetry = async (selectedType: 'internal' | 'external') => {
    if (!previewItem || !user || !mfaVerified || retryLoading) return;

    if (selectedType === 'external' && !selectedCompanyId) {
      setRetryError('外注先を選択してください。');
      return;
    }

    setRetryLoading(true);
    setRetryError(null);
    setRetryMessage(null);

    try {
      const idToken = await user.getIdToken();
      const res = await fetch(
        `${API_BASE_URL}/api/v1/ocr/documents/${encodeURIComponent(previewItem.id)}/retry`,
        {
          method: 'POST',
          headers: {
            Authorization: `Bearer ${idToken}`,
            'Content-Type': 'application/json',
          },
          body: JSON.stringify({
            selected_type: selectedType,
            ...(selectedType === 'external'
              ? { company_id: selectedCompanyId }
              : {}),
          }),
        }
      );

      const data = await res.json().catch(() => ({}));

      if (!res.ok) {
        throw new Error(
          data.detail || '再OCRの依頼に失敗しました。'
        );
      }

      setItems((prev) =>
        prev.map((item) =>
          item.id === previewItem.id
            ? { ...item, status: 'queued', error: undefined }
            : item
        )
      );

      setRetryMessage(
        selectedType === 'internal'
          ? '社内として再OCRを受け付けました。'
          : '外注として再OCRを受け付けました。'
      );
    } catch (err) {
      setRetryError(
        err instanceof Error
          ? err.message
          : '再OCRの依頼に失敗しました。'
      );
    } finally {
      setRetryLoading(false);
    }
  };

  const closePreview = () => {
    setPreviewItem(null);
    setPreviewUrl(null);
    setPreviewError(null);
    setRetryMessage(null);
    setRetryError(null);
  };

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
                <th className="px-4 py-3">操作</th>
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
                  <td className="px-4 py-3">
                    {item.status === 'needs_review' && (
                      <button
                        onClick={() => setPreviewItem(item)}
                        className="whitespace-nowrap rounded-lg bg-amber-100 px-3 py-1.5 text-xs font-medium text-amber-800 hover:bg-amber-200"
                      >
                        確認
                      </button>
                    )}
                  </td>
                </tr>
              ))}

              {!loading && items.length === 0 && !error && (
                <tr>
                  <td
                    colSpan={10}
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

        {previewItem && (
          <div
            className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-3 sm:p-6"
            onClick={closePreview}
          >
            <section
              role="dialog"
              aria-modal="true"
              aria-labelledby="preview-title"
              className="flex max-h-[95vh] w-full max-w-5xl flex-col overflow-hidden rounded-xl bg-white shadow-xl"
              onClick={(event) => event.stopPropagation()}
            >
              <div className="flex items-center justify-between gap-3 border-b px-4 py-3">
                <div className="min-w-0">
                  <h3 id="preview-title" className="font-semibold text-slate-800">
                    確認待ち書類
                  </h3>
                  <p className="truncate text-sm text-slate-500">
                    {previewItem.filename}
                  </p>
                </div>
                <button
                  onClick={closePreview}
                  className="shrink-0 rounded-lg border px-3 py-2 text-sm text-slate-700 hover:bg-slate-100"
                >
                  閉じる
                </button>
              </div>

              <div className="min-h-0 flex-1 overflow-y-auto bg-slate-100 p-2">
                {previewLoading && (
                  <p className="py-12 text-center text-sm text-slate-500">
                    PDFを読み込んでいます...
                  </p>
                )}

                {previewError && (
                  <p className="py-12 text-center text-sm text-red-600">
                    {previewError}
                  </p>
                )}

                {previewUrl && (
                  <iframe
                    title={`${previewItem.filename} のPDFプレビュー`}
                    src={previewUrl}
                    className="h-[45vh] w-full rounded-lg border bg-white sm:h-[55vh]"
                  />
                )}
              </div>

              <div className="shrink-0 space-y-4 overflow-y-auto border-t bg-white p-4">
                <div>
                  <h4 className="mb-2 text-sm font-semibold text-slate-800">
                    再OCRの方法を選択
                  </h4>
                  <button
                    type="button"
                    onClick={() => submitManualRetry('internal')}
                    disabled={retryLoading || previewLoading || Boolean(retryMessage)}
                    className="w-full rounded-lg bg-blue-600 px-4 py-3 text-sm font-medium text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    {retryLoading ? '受付中...' : '社内として再OCR'}
                  </button>
                </div>

                <div className="space-y-2">
                  <label
                    htmlFor="external-company"
                    className="block text-sm font-medium text-slate-700"
                  >
                    外注先
                  </label>
                  <select
                    id="external-company"
                    value={selectedCompanyId}
                    onChange={(event) => setSelectedCompanyId(event.target.value)}
                    disabled={retryLoading || Boolean(retryMessage)}
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm disabled:bg-slate-100"
                  >
                    <option value="">外注先を選択してください</option>
                    {externalCompanies.map((company) => (
                      <option key={company.id} value={company.id}>
                        {company.name}
                      </option>
                    ))}
                  </select>

                  {companyError && (
                    <p className="text-sm text-red-600">{companyError}</p>
                  )}

                  <button
                    type="button"
                    onClick={() => submitManualRetry('external')}
                    disabled={
                      retryLoading ||
                      previewLoading ||
                      !selectedCompanyId ||
                      Boolean(companyError) ||
                      Boolean(retryMessage)
                    }
                    className="w-full rounded-lg bg-emerald-600 px-4 py-3 text-sm font-medium text-white hover:bg-emerald-700 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    {retryLoading ? '受付中...' : '外注として再OCR'}
                  </button>
                </div>

                {retryMessage && (
                  <p className="rounded-lg bg-green-50 p-3 text-sm text-green-700">
                    {retryMessage}
                  </p>
                )}

                {retryError && (
                  <p className="rounded-lg bg-red-50 p-3 text-sm text-red-700">
                    {retryError}
                  </p>
                )}
              </div>
            </section>
          </div>
        )}
      </main>
    </div>
  );
}
