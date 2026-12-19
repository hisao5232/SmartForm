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

type BreakdownField =
  | 'customer'
  | 'machine_name'
  | 'repair_staff'
  | 'repair_location_type';

interface BreakdownItem {
  name: string;
  count: number;
  percentage: number;
}

interface BreakdownData {
  total: number;
  items: BreakdownItem[];
}

interface AnalyticsResults {
  重機: CategoryData;
  小物: CategoryData;
  車両: CategoryData;
  breakdown: Record<BreakdownField, BreakdownData>;
}

const breakdownOptions: { value: BreakdownField; label: string }[] = [
  { value: 'customer', label: '得意先名' },
  { value: 'machine_name', label: '機械名' },
  { value: 'repair_staff', label: '修理担当者名' },
  { value: 'repair_location_type', label: '通常修理／出張修理' },
];

const categories = ['重機', '小物', '車両'] as const;
type Category = (typeof categories)[number];

const categoryColors: Record<Category, string[]> = {
  重機: ['#2563eb', '#0d9488', '#7c3aed', '#ea580c', '#64748b', '#db2777'],
  小物: ['#0891b2', '#65a30d', '#9333ea', '#d97706', '#475569', '#e11d48'],
  車両: ['#0f766e', '#4f46e5', '#ca8a04', '#be123c', '#0284c7', '#6b7280'],
};

const emptyBreakdown: BreakdownData = { total: 0, items: [] };

const emptyResults: AnalyticsResults = {
  重機: { total: 0, staff: [] },
  小物: { total: 0, staff: [] },
  車両: { total: 0, staff: [] },
  breakdown: {
    customer: { ...emptyBreakdown },
    machine_name: { ...emptyBreakdown },
    repair_staff: { ...emptyBreakdown },
    repair_location_type: { ...emptyBreakdown },
  },
};

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL ||
  'https://smartform-backend-lvsgl2wxtq-an.a.run.app';

export default function AnalyticsPage() {
  const router = useRouter();
  const { user, loading: authLoading, mfaVerified } = useAuth();

  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');

  // 分析の絞り込み条件
  const [machineCategory, setMachineCategory] = useState('');
  const [repairStaff, setRepairStaff] = useState('');
  const [customerType, setCustomerType] = useState('');
  const [repairLocationType, setRepairLocationType] = useState('');
  const [hasTokujiken, setHasTokujiken] = useState('');
  const [staffList, setStaffList] = useState<string[]>([]);

  const [results, setResults] = useState<AnalyticsResults>(emptyResults);
  const [displayField, setDisplayField] = useState<BreakdownField>('customer');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [hasLoaded, setHasLoaded] = useState(false);

  useEffect(() => {
    if (!authLoading && (!user || !mfaVerified)) {
      router.replace('/login');
    }
  }, [user, authLoading, mfaVerified, router]);

  // 担当者マスターを取得
  useEffect(() => {
    const fetchStaff = async () => {
      if (!user || !mfaVerified) return;

      try {
        const idToken = await user.getIdToken();
        const res = await fetch(`${API_BASE_URL}/api/v1/ocr/staff`, {
          headers: {
            Authorization: `Bearer ${idToken}`,
          },
        });

        if (!res.ok) {
          throw new Error('担当者一覧の取得に失敗しました。');
        }

        const data = await res.json();
        setStaffList(data.staff || []);
      } catch (err) {
        setError(
          err instanceof Error ? err.message : '担当者一覧の取得に失敗しました。'
        );
      }
    };

    fetchStaff();
  }, [user, mfaVerified]);

  const fetchAnalytics = useCallback(async (
    requestedStartDate: string,
    requestedEndDate: string,
    requestedMachineCategory = '',
    requestedRepairStaff = '',
    requestedCustomerType = '',
    requestedRepairLocationType = '',
    requestedHasTokujiken = '',
  ) => {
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
      if (requestedMachineCategory) params.set('machine_category', requestedMachineCategory);
      if (requestedRepairStaff) params.set('repair_staff', requestedRepairStaff);
      if (requestedCustomerType) params.set('customer_type', requestedCustomerType);
      if (requestedRepairLocationType) params.set('repair_location_type', requestedRepairLocationType);
      if (requestedHasTokujiken) params.set('has_tokujiken', requestedHasTokujiken);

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

          <h3 className="mb-4 mt-6 font-semibold text-slate-800">絞り込み条件</h3>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <label className="flex flex-col gap-1 text-sm text-slate-600">
              機械分類
              <select
                value={machineCategory}
                onChange={(e) => setMachineCategory(e.target.value)}
                className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-slate-800"
              >
                <option value="">すべて</option>
                <option value="重機">重機</option>
                <option value="小物">小物</option>
                <option value="車両">車両</option>
              </select>
            </label>

            <label className="flex flex-col gap-1 text-sm text-slate-600">
              担当者
              <select
                value={repairStaff}
                onChange={(e) => setRepairStaff(e.target.value)}
                className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-slate-800"
              >
                <option value="">すべて</option>
                {staffList.map((staff) => (
                  <option key={staff} value={staff}>{staff}</option>
                ))}
              </select>
            </label>

            <label className="flex flex-col gap-1 text-sm text-slate-600">
              顧客区分
              <select
                value={customerType}
                onChange={(e) => setCustomerType(e.target.value)}
                className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-slate-800"
              >
                <option value="">すべて</option>
                <option value="own_lease">自社リース</option>
                <option value="client">客先</option>
              </select>
            </label>

            <label className="flex flex-col gap-1 text-sm text-slate-600">
              修理場所
              <select
                value={repairLocationType}
                onChange={(e) => setRepairLocationType(e.target.value)}
                className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-slate-800"
              >
                <option value="">すべて</option>
                <option value="on_site">通常修理</option>
                <option value="dispatch">出張修理</option>
              </select>
            </label>

            <label className="flex flex-col gap-1 text-sm text-slate-600">
              特自検
              <select
                value={hasTokujiken}
                onChange={(e) => setHasTokujiken(e.target.value)}
                className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-slate-800"
              >
                <option value="">すべて</option>
                <option value="true">あり</option>
                <option value="false">なし</option>
              </select>
            </label>
          </div>

          <div className="mt-5 flex flex-wrap gap-3">
            <button
              onClick={() => fetchAnalytics(
                startDate,
                endDate,
                machineCategory,
                repairStaff,
                customerType,
                repairLocationType,
                hasTokujiken,
              )}
              disabled={loading}
              className="rounded-lg bg-blue-600 px-5 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
            >
              {loading ? '集計中...' : 'この条件で集計する'}
            </button>

            <button
              onClick={() => {
                setStartDate('');
                setEndDate('');
                setMachineCategory('');
                setRepairStaff('');
                setCustomerType('');
                setRepairLocationType('');
                setHasTokujiken('');
                fetchAnalytics('', '', '', '', '', '', '');
              }}
              disabled={loading}
              className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm text-slate-700 hover:bg-slate-100 disabled:opacity-50"
            >
              すべての条件をクリア
            </button>
          </div>

          <p className="mt-3 text-xs text-slate-500">
            期間・絞り込み条件を指定して「この条件で集計する」を押してください。
            すべて未指定の場合は全期間・全件を集計します。
          </p>

          <div className="mt-6 border-t border-slate-200 pt-5">
            <label className="flex max-w-sm flex-col gap-2 text-sm font-medium text-slate-700">
              表示項目
              <select
                value={displayField}
                onChange={(e) => setDisplayField(e.target.value as BreakdownField)}
                className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-slate-800"
              >
                {breakdownOptions.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </label>
            <p className="mt-2 text-xs text-slate-500">
              上記の絞り込み条件に一致した報告書を、選択した項目ごとに集計します。
            </p>
          </div>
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
            <section className="rounded-xl border bg-white p-5 shadow-sm">
              <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-lg font-semibold text-slate-800">
                  {breakdownOptions.find((option) => option.value === displayField)?.label}別集計
                </h3>
                <p className="text-sm text-slate-600">
                  合計{' '}
                  <span className="text-xl font-bold text-slate-800">
                    {results.breakdown[displayField].total.toLocaleString('ja-JP')}
                  </span>{' '}
                  件
                </p>
              </div>

              {results.breakdown[displayField].items.length === 0 ? (
                <div className="rounded-lg bg-slate-50 p-8 text-center text-sm text-slate-500">
                  データがありません。
                </div>
              ) : (
                <div className="grid grid-cols-1 items-center gap-6 lg:grid-cols-2">
                  <div className="h-72 min-w-0">
                    <ResponsiveContainer width="100%" height="100%">
                      <PieChart>
                        <Pie
                          data={results.breakdown[displayField].items}
                          dataKey="count"
                          nameKey="name"
                          cx="50%"
                          cy="50%"
                          outerRadius={95}
                          label={({ name, percent }) =>
                            `${name} ${(Number(percent ?? 0) * 100).toFixed(1)}%`
                          }
                        >
                          {results.breakdown[displayField].items.map((item, index) => (
                            <Cell
                              key={`${item.name}-${index}`}
                              fill={['#2563eb', '#0d9488', '#7c3aed', '#ea580c', '#64748b', '#db2777'][index % 6]}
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
                          <th className="px-3 py-3">項目</th>
                          <th className="px-3 py-3 text-right">件数</th>
                          <th className="px-3 py-3 text-right">構成比</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {results.breakdown[displayField].items.map((item) => (
                          <tr key={item.name} className="hover:bg-slate-50">
                            <td className="px-3 py-3 font-medium text-slate-800">
                              {item.name}
                            </td>
                            <td className="px-3 py-3 text-right text-slate-700">
                              {item.count.toLocaleString('ja-JP')} 件
                            </td>
                            <td className="px-3 py-3 text-right text-slate-700">
                              {item.percentage.toFixed(1)}%
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </section>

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
