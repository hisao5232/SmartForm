'use client';

import { useState, useEffect } from 'react';
import { useRouter } from 'next/navigation';
import { useAuth } from '@/lib/AuthProvider';
import Header from '@/app/components/Header';
import {
  PieChart,
  Pie,
  Cell,
  ResponsiveContainer,
  Tooltip,
  Legend,
} from 'recharts';

type AggregationType = 'staff' | 'supplier';

interface AnalyticsResult {
  aggregation_type: AggregationType;
  report_count: number;
  work_time_minutes?: number;
  own_lease_work_time_minutes?: number;
  client_work_time_minutes?: number;
  travel_time_minutes?: number;
  indirect_travel_report_count?: number;
  machine_category_breakdown?: {
    重機: number;
    小物: number;
    車両: number;
  };
  total_time_minutes?: number;
  part_row_count?: number;
  amount_total?: number;
  uncalculable_part_row_count?: number;
  supplier_names?: string[];
  top_parts?: {
    part_name?: string | null;
    purchase_amount: number;
    date?: string | null;
    machine_name?: string | null;
    management_no?: string | null;
    customer_type?: string | null;
    part_no?: string | null;
  }[];
  parts_offset?: number;
  has_more_parts?: boolean;
}

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL ||
  'https://smartform-backend-lvsgl2wxtq-an.a.run.app';

const customers = [
  '厚木リース機',
  '相模原リース機',
  '大和リース機',
  '町田リース機',
  '双葉リース機',
  '先方機',
];

const sites = [
  '大和',
  '町田',
  '厚木',
  '相模原',
  '工場',
  '第２',
  '出張修理',
];

function formatTime(minutes: number): string {
  const hours = Math.floor(minutes / 60);
  const remainingMinutes = minutes % 60;

  if (hours === 0) return `${remainingMinutes}分`;
  if (remainingMinutes === 0) return `${hours}時間`;
  return `${hours}時間${remainingMinutes}分`;
}

function formatAmount(amount: number): string {
  return new Intl.NumberFormat('ja-JP', {
    style: 'currency',
    currency: 'JPY',
    maximumFractionDigits: 0,
  }).format(amount);
}

export default function DetailedAnalyticsPage() {
  const router = useRouter();
  const { user, loading: authLoading, mfaVerified } = useAuth();

  const [aggregationType, setAggregationType] =
    useState<AggregationType>('staff');

  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [customer, setCustomer] = useState('');
  const [machineName, setMachineName] = useState('');
  const [managementNo, setManagementNo] = useState('');
  const [siteFilter, setSiteFilter] = useState('');
  const [repairStaff, setRepairStaff] = useState('');
  const [supplier, setSupplier] = useState('');

  const [staffList, setStaffList] = useState<string[]>([]);
  const [result, setResult] = useState<AnalyticsResult | null>(null);
  const [partsOffset, setPartsOffset] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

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
        const response = await fetch(
          `${API_BASE_URL}/api/v1/ocr/staff`,
          {
            headers: {
              Authorization: `Bearer ${idToken}`,
            },
          }
        );

        if (!response.ok) {
          throw new Error('担当者一覧の取得に失敗しました。');
        }

        const data = await response.json();
        setStaffList(data.staff || []);
      } catch (err) {
        setError(
          err instanceof Error
            ? err.message
            : '担当者一覧の取得に失敗しました。'
        );
      }
    };

    fetchStaff();
  }, [user, mfaVerified]);

  const handleAggregate = async (offset = 0) => {
    if (!user || !mfaVerified) return;

    if (startDate && endDate && startDate > endDate) {
      setError('開始日は終了日以前の日付を指定してください。');
      return;
    }

    if (aggregationType === 'staff' && !repairStaff) {
      setError('作業者を選択してください。');
      return;
    }

    if (aggregationType === 'supplier' && !supplier.trim()) {
      setError('仕入先名を入力してください。');
      return;
    }

    setLoading(true);
    setError(null);

    if (offset === 0) {
      setResult(null);
    }

    try {
      const idToken = await user.getIdToken();
      const params = new URLSearchParams();

      params.set('aggregation_type', aggregationType);

      if (startDate) params.set('start_date', startDate);
      if (endDate) params.set('end_date', endDate);
      if (customer) params.set('customer', customer);
      if (machineName.trim()) {
        params.set('machine_name', machineName.trim());
      }
      if (managementNo.trim()) {
        params.set('management_no', managementNo.trim());
      }
      if (siteFilter) params.set('site_filter', siteFilter);

      if (aggregationType === 'staff') {
        params.set('repair_staff', repairStaff);
      } else {
        params.set('supplier', supplier.trim());
        params.set('parts_offset', String(offset));
      }

      const response = await fetch(
        `${API_BASE_URL}/api/v1/ocr/detailed-analytics?${params.toString()}`,
        {
          headers: {
            Authorization: `Bearer ${idToken}`,
          },
        }
      );

      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        throw new Error(
          data.detail || '詳細集計データの取得に失敗しました。'
        );
      }

      const data = await response.json();
      setResult(data.results);
      setPartsOffset(offset);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : '集計中にエラーが発生しました。'
      );
    } finally {
      setLoading(false);
    }
  };

  const handleReset = () => {
    setStartDate('');
    setEndDate('');
    setCustomer('');
    setMachineName('');
    setManagementNo('');
    setSiteFilter('');
    setRepairStaff('');
    setSupplier('');
    setResult(null);
    setPartsOffset(0);
    setError(null);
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
        <div className="mb-6">
          <h2 className="text-xl font-semibold text-slate-800">
            詳細集計
          </h2>
          <p className="mt-1 text-sm text-slate-500">
            作業者別の作業時間、仕入先別の部品購入金額を集計できます。
          </p>
        </div>

        {/* 集計モード */}
        <section className="mb-6 rounded-xl border bg-white p-5 shadow-sm">
          <h3 className="mb-4 font-semibold text-slate-800">
            集計種別
          </h3>

          <div className="flex flex-wrap gap-3">
            <button
              type="button"
              onClick={() => {
                setAggregationType('staff');
                setResult(null);
                setError(null);
              }}
              className={`rounded-lg border px-5 py-3 text-sm font-medium transition-colors ${
                aggregationType === 'staff'
                  ? 'border-blue-600 bg-blue-50 text-blue-700'
                  : 'border-slate-300 text-slate-600 hover:bg-slate-50'
              }`}
            >
              作業者別集計
            </button>

            <button
              type="button"
              onClick={() => {
                setAggregationType('supplier');
                setResult(null);
                setError(null);
              }}
              className={`rounded-lg border px-5 py-3 text-sm font-medium transition-colors ${
                aggregationType === 'supplier'
                  ? 'border-blue-600 bg-blue-50 text-blue-700'
                  : 'border-slate-300 text-slate-600 hover:bg-slate-50'
              }`}
            >
              仕入先別集計
            </button>
          </div>
        </section>

        {/* 共通絞り込み条件 */}
        <section className="mb-6 rounded-xl border bg-white p-5 shadow-sm">
          <h3 className="mb-4 font-semibold text-slate-800">
            絞り込み条件
          </h3>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <label className="flex flex-col gap-1 text-sm text-slate-600">
              得意先
              <select
                value={customer}
                onChange={(e) => setCustomer(e.target.value)}
                className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-slate-800"
              >
                <option value="">すべて</option>
                {customers.map((item) => (
                  <option key={item} value={item}>
                    {item}
                  </option>
                ))}
              </select>
            </label>

            <label className="flex flex-col gap-1 text-sm text-slate-600">
              機械名（部分一致）
              <input
                type="text"
                value={machineName}
                onChange={(e) => setMachineName(e.target.value)}
                placeholder="機械名を入力"
                className="rounded-lg border border-slate-300 px-3 py-2 text-slate-800"
              />
            </label>

            <label className="flex flex-col gap-1 text-sm text-slate-600">
              管理番号（部分一致）
              <input
                type="text"
                value={managementNo}
                onChange={(e) => setManagementNo(e.target.value)}
                placeholder="管理番号を入力"
                className="rounded-lg border border-slate-300 px-3 py-2 text-slate-800"
              />
            </label>

            <label className="flex flex-col gap-1 text-sm text-slate-600">
              現場名
              <select
                value={siteFilter}
                onChange={(e) => setSiteFilter(e.target.value)}
                className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-slate-800"
              >
                <option value="">すべて</option>
                {sites.map((item) => (
                  <option key={item} value={item}>
                    {item}
                  </option>
                ))}
              </select>
            </label>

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
          </div>

          {/* 集計種別ごとの条件 */}
          <div className="mt-5 border-t border-slate-200 pt-5">
            {aggregationType === 'staff' ? (
              <div>
                <h3 className="mb-3 text-sm font-semibold text-slate-700">
                  表示項目
                </h3>
                <label className="flex max-w-md flex-col gap-1 text-sm text-slate-600">
                  作業者名
                <select
                  value={repairStaff}
                  onChange={(e) => setRepairStaff(e.target.value)}
                  className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-slate-800"
                >
                  <option value="">作業者を選択してください</option>
                  {staffList.map((staff) => (
                    <option key={staff} value={staff}>
                      {staff}
                    </option>
                  ))}
                </select>
                </label>
              </div>
            ) : (
              <label className="flex max-w-md flex-col gap-1 text-sm text-slate-600">
                仕入先名（部分一致）
                <input
                  type="text"
                  value={supplier}
                  onChange={(e) => setSupplier(e.target.value)}
                  placeholder="仕入先名を入力"
                  className="rounded-lg border border-slate-300 px-3 py-2 text-slate-800"
                />
              </label>
            )}
          </div>

          <div className="mt-6 flex flex-wrap gap-3">
            <button
              type="button"
              onClick={() => handleAggregate(0)}
              disabled={loading}
              className="rounded-lg bg-blue-600 px-6 py-2.5 text-sm font-medium text-white transition-colors hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {loading ? '集計中...' : '集計する'}
            </button>

            <button
              type="button"
              onClick={handleReset}
              disabled={loading}
              className="rounded-lg border border-slate-300 px-6 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              条件をリセット
            </button>
          </div>
        </section>

        {/* エラー表示 */}
        {error && (
          <div className="mb-6 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
            {error}
          </div>
        )}

        {/* 集計結果 */}
        {result && (
          <section className="rounded-xl border bg-white p-5 shadow-sm">
            <h3 className="mb-5 font-semibold text-slate-800">
              集計結果
            </h3>

            {result.aggregation_type === 'staff' ? (
              <>
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
                <ResultCard
                  label="報告書件数"
                  value={`${result.report_count} 件`}
                />
                <ResultCard
                  label="自社リース機の作業時間"
                  value={formatTime(result.own_lease_work_time_minutes || 0)}
                />
                <ResultCard
                  label="先方リース機の作業時間"
                  value={formatTime(result.client_work_time_minutes || 0)}
                />
                <ResultCard
                  label="間接出張時間"
                  value={formatTime(result.travel_time_minutes || 0)}
                />
                <ResultCard
                  label="間接出張費あり報告書件数"
                  value={`${result.indirect_travel_report_count || 0} 件`}
                />
                <ResultCard
                  label="合計時間"
                  value={formatTime(result.total_time_minutes || 0)}
                  highlight
                />
              </div>

              {/* 機械分類別の報告書件数 */}
              {(() => {
                const categoryData = [
                  { name: '重機', value: result.machine_category_breakdown?.['重機'] ?? 0 },
                  { name: '小物', value: result.machine_category_breakdown?.['小物'] ?? 0 },
                  { name: '車両', value: result.machine_category_breakdown?.['車両'] ?? 0 },
                ];
                const categoryTotal = categoryData.reduce(
                  (sum, item) => sum + item.value,
                  0
                );

                return (
                  <div className="mt-8 border-t border-slate-200 pt-6">
                    <h4 className="mb-2 font-semibold text-slate-800">
                      機械分類別の報告書件数
                    </h4>
                    <p className="mb-4 text-sm text-slate-500">
                      重機・小物・車両の報告書件数と構成比
                    </p>

                    {categoryTotal > 0 ? (
                      <div className="h-80 w-full">
                        <ResponsiveContainer width="100%" height="100%">
                          <PieChart>
                            <Pie
                              data={categoryData}
                              dataKey="value"
                              nameKey="name"
                              cx="50%"
                              cy="50%"
                              outerRadius={105}
                              label={({ name, percent }) =>
                                `${name} ${((percent ?? 0) * 100).toFixed(1)}%`
                              }
                            >
                              {categoryData.map((entry, index) => (
                                <Cell
                                  key={entry.name}
                                  fill={['#2563eb', '#0d9488', '#f59e0b'][index]}
                                />
                              ))}
                            </Pie>
                            <Tooltip formatter={(value) => [`${value} 件`, '報告書件数']} />
                            <Legend />
                          </PieChart>
                        </ResponsiveContainer>
                      </div>
                    ) : (
                      <p className="rounded-lg bg-slate-50 p-6 text-center text-sm text-slate-500">
                        該当する機械分類のデータはありません。
                      </p>
                    )}

                    <p className="mt-2 text-xs text-slate-400">
                      ※ 分類が重機・小物・車両の報告書を対象としています。
                    </p>
                  </div>
                );
              })()}
              </>
            ) : (
              <>
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-2">
                  <ResultCard
                    label="報告書件数"
                    value={`${result.report_count} 件`}
                  />
                  <ResultCard
                    label="該当部品行数"
                    value={`${result.part_row_count || 0} 行`}
                  />
                  <ResultCard
                    label="仕入金額合計"
                    value={formatAmount(result.amount_total || 0)}
                    highlight
                  />
                  <ResultCard
                    label="金額計算できなかった部品行数"
                    value={`${result.uncalculable_part_row_count || 0} 行`}
                  />
                </div>

                <div className="mt-8 border-t border-slate-200 pt-6">
                  <h4 className="mb-3 font-semibold text-slate-800">
                    該当する仕入先一覧
                  </h4>
                  {result.supplier_names?.length ? (
                    <div className="flex flex-wrap gap-2">
                      {result.supplier_names.map((name) => (
                        <span
                          key={name}
                          className="rounded-full bg-blue-50 px-3 py-1.5 text-sm text-blue-800"
                        >
                          {name}
                        </span>
                      ))}
                    </div>
                  ) : (
                    <p className="text-sm text-slate-500">
                      該当する仕入先はありません。
                    </p>
                  )}
                </div>

                <div className="mt-8 border-t border-slate-200 pt-6">
                  <h4 className="mb-2 font-semibold text-slate-800">
                    単価の高い部品ランキング
                  </h4>
                  <p className="mb-4 text-sm text-slate-500">
                    単価の高い順に10件ずつ表示します。
                  </p>

                  {result.top_parts?.length ? (
                    <>
                      <div className="overflow-x-auto">
                        <table className="w-full min-w-[900px] border-collapse text-left text-sm">
                          <thead>
                            <tr className="border-b bg-slate-50 text-slate-600">
                              <th className="px-3 py-3">順位</th>
                              <th className="px-3 py-3">部品名</th>
                              <th className="px-3 py-3">報告日</th>
                              <th className="px-3 py-3">機械名</th>
                              <th className="px-3 py-3">管理番号</th>
                              <th className="px-3 py-3">機械区分</th>
                              <th className="px-3 py-3">部品番号</th>
                              <th className="px-3 py-3 text-right">単価</th>
                            </tr>
                          </thead>
                          <tbody>
                            {result.top_parts.map((part, index) => (
                              <tr
                                key={`${result.parts_offset || 0}-${index}`}
                                className="border-b border-slate-100 hover:bg-slate-50"
                              >
                                <td className="px-3 py-3">
                                  {(result.parts_offset || 0) + index + 1}
                                </td>
                                <td className="px-3 py-3">
                                  {part.part_name || '不明'}
                                </td>
                                <td className="px-3 py-3">
                                  {part.date || '－'}
                                </td>
                                <td className="px-3 py-3">
                                  {part.machine_name || '－'}
                                </td>
                                <td className="px-3 py-3">
                                  {part.management_no || '－'}
                                </td>
                                <td className="px-3 py-3">
                                  {part.customer_type === 'own_lease'
                                    ? '自社リース機'
                                    : part.customer_type === 'client'
                                      ? '先方機'
                                      : '不明'}
                                </td>
                                <td className="px-3 py-3">
                                  {part.part_no || '－'}
                                </td>
                                <td className="px-3 py-3 text-right font-semibold text-blue-700">
                                  {formatAmount(part.purchase_amount)}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>

                      {result.has_more_parts && (
                        <div className="mt-5 text-center">
                          <button
                            type="button"
                            onClick={() => handleAggregate(partsOffset + 10)}
                            disabled={loading}
                            className="rounded-lg border border-blue-300 px-6 py-2.5 text-sm font-medium text-blue-700 hover:bg-blue-50 disabled:cursor-not-allowed disabled:opacity-50"
                          >
                            {loading ? '読み込み中...' : '次へ'}
                          </button>
                        </div>
                      )}
                    </>
                  ) : (
                    <p className="rounded-lg bg-slate-50 p-6 text-center text-sm text-slate-500">
                      該当する部品データはありません。
                    </p>
                  )}
                </div>
              </>
            )}
          </section>
        )}
      </main>
    </div>
  );
}

function ResultCard({
  label,
  value,
  highlight = false,
}: {
  label: string;
  value: string;
  highlight?: boolean;
}) {
  return (
    <div
      className={`rounded-xl border p-5 ${
        highlight
          ? 'border-blue-200 bg-blue-50'
          : 'border-slate-200 bg-slate-50'
      }`}
    >
      <p className="text-sm text-slate-500">{label}</p>
      <p
        className={`mt-2 text-2xl font-bold ${
          highlight ? 'text-blue-700' : 'text-slate-800'
        }`}
      >
        {value}
      </p>
    </div>
  );
}
