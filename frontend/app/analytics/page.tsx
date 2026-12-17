'use client';

import { useState, useEffect, useCallback } from 'react';
import { useRouter } from 'next/navigation';
import { useAuth } from '@/lib/AuthProvider';
import Header from '@/app/components/Header';
import {
  PieChart,
  Pie,
  Cell,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from 'recharts';

interface StaffData {
  name: string;
  count: number;
  percentage: number;
}

interface CategoryData {
  total: number;
  staff: StaffData[];
}

interface AnalyticsResults {
  重機: CategoryData;
  小物: CategoryData;
  車両: CategoryData;
}

const categories = ['重機', '小物', '車両'] as const;
type Category = (typeof categories)[number];

const categoryColors: Record<Category, string[]> = {
  重機: ['#2563eb', '#0d9488', '#7c3aed', '#ea580c', '#64748b', '#db2777'],
  小物: ['#0891b2', '#65a30d', '#9333ea', '#d97706', '#475569', '#e11d48'],
  車両: ['#0f766e', '#4f46e5', '#ca8a04', '#be123c', '#0284c7', '#6b7280'],
};

const emptyResults: AnalyticsResults = {
  重機: { total: 0, staff: [] },
  小物: { total: 0, staff: [] },
  車両: { total: 0, staff: [] },
};

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL ||
  'https://smartform-backend-lvsgl2wxtq-an.a.run.app';

export default function AnalyticsPage() {
  const router = useRouter();
  const { user, loading: authLoading, mfaVerified } = useAuth();

  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [results, setResults] = useState<AnalyticsResults>(emptyResults);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [hasLoaded, setHasLoaded] = useState(false);

  useEffect(() => {
    if (!authLoading && (!user || !mfaVerified)) {
      router.replace('/login');
    }
  }, [user, authLoading, mfaVerified, router]);

  const fetchAnalytics = useCallback(async (requestedStartDate: string, requestedEndDate: string) => {
    if (!user || !mfaVerified) return;

    if (requestedStartDate && requestedEndDate && requestedStartDate > requestedEndDate) {
      setError('開始日は終了日以前の日付を指定してください。');
      return;
    }

    setLoading(true);
    setError(null);

    try {
      const idToken = await user.getIdToken();
      const params = new URLSearchParams();

      if (requestedStartDate) params.set('start_date', requestedStartDate);
      if (requestedEndDate) params.set('end_date', requestedEndDate);

      const query = params.toString();
      const url = `${API_BASE_URL}/api/v1/ocr/analytics${query ? `?${query}` : ''}`;

      const res = await fetch(url, {
        headers: {
          Authorization: `Bearer ${idToken}`,
        },
      });

      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(data.detail || '分析データの取得に失敗しました。');
      }

      const data = await res.json();
      setResults(data.results || emptyResults);
      setHasLoaded(true);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'エラーが発生しました。'
      );
    } finally {
      setLoading(false);
    }
  }, [user, mfaVerified]);

  useEffect(() => {
    if (!authLoading && user && mfaVerified) {
      fetchAnalytics('', '');
    }
  }, [authLoading, user, mfaVerified, fetchAnalytics]);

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
        <div className="mb-6">
          <h2 className="text-xl font-semibold text-slate-800">分析</h2>
          <p className="mt-1 text-sm text-slate-500">
            機械分類ごとの作業者別報告書件数と構成比を確認できます。
          </p>
        </div>

        <section className="mb-6 rounded-xl border bg-white p-5 shadow-sm">
          <h3 className="mb-4 font-semibold text-slate-800">集計期間</h3>

          <div className="flex flex-wrap items-end gap-4">
            <label className="flex flex-col gap-1 text-sm text-slate-600">
              開始日
              <input
                type="date"
                value={startDate}
                onChange={(e) => setStartDate(e.target.value)}
                className="rounded-lg border border-slate-300 px-3 py-2 text-slate-800"
              />
            </label>

            <label className="flex flex-col gap-1 text-sm text-slate-600">
              終了日
              <input
                type="date"
                value={endDate}
                onChange={(e) => setEndDate(e.target.value)}
                className="rounded-lg border border-slate-300 px-3 py-2 text-slate-800"
              />
            </label>

            <button
              onClick={() => fetchAnalytics(startDate, endDate)}
              disabled={loading}
              className="rounded-lg bg-blue-600 px-5 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
            >
              {loading ? '集計中...' : '集計する'}
            </button>

            <button
              onClick={() => {
                setStartDate('');
                setEndDate('');
                fetchAnalytics('', '');
              }}
              className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm text-slate-700 hover:bg-slate-100"
            >
              全期間に戻す
            </button>
          </div>

          <p className="mt-3 text-xs text-slate-500">
            開始日・終了日を両方未指定にすると全期間を集計します。
          </p>
        </section>

        {error && (
          <div className="mb-6 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
            {error}
          </div>
        )}

        {loading && !hasLoaded ? (
          <div className="rounded-xl border bg-white p-8 text-center text-slate-500">
            分析データを取得しています...
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-6">
            {categories.map((category) => {
              const categoryData = results[category];
              const colors = categoryColors[category];

              return (
                <section
                  key={category}
                  className="rounded-xl border bg-white p-5 shadow-sm"
                >
                  <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-lg font-semibold text-slate-800">
                      {category}
                    </h3>
                    <p className="text-sm text-slate-600">
                      合計{' '}
                      <span className="text-xl font-bold text-slate-800">
                        {categoryData.total.toLocaleString('ja-JP')}
                      </span>{' '}
                      件
                    </p>
                  </div>

                  {categoryData.staff.length === 0 ? (
                    <div className="rounded-lg bg-slate-50 p-8 text-center text-sm text-slate-500">
                      データがありません。
                    </div>
                  ) : (
                    <div className="grid grid-cols-1 items-center gap-6 lg:grid-cols-2">
                      <div className="h-72 min-w-0">
                        <ResponsiveContainer width="100%" height="100%">
                          <PieChart>
                            <Pie
                              data={categoryData.staff}
                              dataKey="count"
                              nameKey="name"
                              cx="50%"
                              cy="50%"
                              outerRadius={95}
                              label={({ name, percent }) =>
                                `${name} ${(Number(percent ?? 0) * 100).toFixed(1)}%`
                              }
                            >
                              {categoryData.staff.map((staff, index) => (
                                <Cell
                                  key={`${staff.name}-${index}`}
                                  fill={colors[index % colors.length]}
                                />
                              ))}
                            </Pie>
                            <Tooltip
                              formatter={(value) => [`${value} 件`, '報告書数']}
                            />
                            <Legend />
                          </PieChart>
                        </ResponsiveContainer>
                      </div>

                      <div className="overflow-x-auto">
                        <table className="w-full text-left text-sm">
                          <thead className="bg-slate-100 text-slate-700">
                            <tr>
                              <th className="px-3 py-3">作業者</th>
                              <th className="px-3 py-3 text-right">件数</th>
                              <th className="px-3 py-3 text-right">構成比</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-100">
                            {categoryData.staff.map((staff) => (
                              <tr
                                key={staff.name}
                                className="hover:bg-slate-50"
                              >
                                <td className="px-3 py-3 font-medium text-slate-800">
                                  {staff.name}
                                </td>
                                <td className="px-3 py-3 text-right text-slate-700">
                                  {staff.count.toLocaleString('ja-JP')} 件
                                </td>
                                <td className="px-3 py-3 text-right text-slate-700">
                                  {staff.percentage.toFixed(1)}%
                                </td>
                              </tr>
                            ))}
                          </tbody>
                          <tfoot className="border-t-2 bg-slate-50 font-semibold">
                            <tr>
                              <td className="px-3 py-3">合計</td>
                              <td className="px-3 py-3 text-right">
                                {categoryData.total.toLocaleString('ja-JP')} 件
                              </td>
                              <td className="px-3 py-3 text-right">
                                {categoryData.total > 0 ? '100.0%' : '0.0%'}
                              </td>
                            </tr>
                          </tfoot>
                        </table>
                      </div>
                    </div>
                  )}
                </section>
              );
            })}
          </div>
        )}
      </main>
    </div>
  );
}
