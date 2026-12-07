
'use client';

import { useState, type FormEvent } from 'react';
import { useRouter } from 'next/navigation';
import QRCode from 'qrcode';
import {
  signInWithEmailAndPassword,
  sendEmailVerification,
  signOut,
  multiFactor,
  TotpMultiFactorGenerator,
  getMultiFactorResolver,
  type MultiFactorResolver,
} from 'firebase/auth';
import { auth } from '@/lib/firebase';

type Stage = 'login' | 'enroll' | 'challenge';

export default function LoginPage() {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [code, setCode] = useState('');
  const [stage, setStage] = useState<Stage>('login');
  const [qrCode, setQrCode] = useState('');
  const [secret, setSecret] = useState<
    Awaited<ReturnType<typeof TotpMultiFactorGenerator.generateSecret>> | null
  >(null);
  const [resolver, setResolver] = useState<MultiFactorResolver | null>(null);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [loading, setLoading] = useState(false);

  const router = useRouter();

  const startEnrollment = async (
    user: NonNullable<typeof auth.currentUser>
  ) => {
    const session = await multiFactor(user).getSession();

    const newSecret =
      await TotpMultiFactorGenerator.generateSecret(session);

    const qrUrl = newSecret.generateQrCodeUrl(
      user.email || email,
      'SmartForm'
    );

    const image = await QRCode.toDataURL(qrUrl);

    setSecret(newSecret);
    setQrCode(image);
    setStage('enroll');
  };

  const handleLogin = async (e: FormEvent) => {
    e.preventDefault();
    setError('');
    setMessage('');
    setLoading(true);

    try {
      const credential = await signInWithEmailAndPassword(
        auth,
        email,
        password
      );

      const user = credential.user;

      if (!user.emailVerified) {
        await sendEmailVerification(user);
        await signOut(auth);

        setMessage(
          '確認メールを送信しました。メール内のリンクを開いて確認後、もう一度ログインしてください。'
        );
        return;
      }

      const factors = multiFactor(user).enrolledFactors;
      const hasTotp = factors.some(
        (factor) => factor.factorId === TotpMultiFactorGenerator.FACTOR_ID
      );

      if (hasTotp) {
        await signOut(auth);
        setError(
          'TOTP登録済みアカウントですが、追加認証が要求されませんでした。管理者に確認してください。'
        );
        return;
      }

      await startEnrollment(user);
    } catch (err: unknown) {
      const firebaseError = err as { code?: string; message?: string };

      if (firebaseError.code === 'auth/multi-factor-auth-required') {
        try {
          const multiFactorResolver = getMultiFactorResolver(
            auth,
            err as Parameters<typeof getMultiFactorResolver>[1]
          );

          const totpHint = multiFactorResolver.hints.find(
            (hint) =>
              hint.factorId === TotpMultiFactorGenerator.FACTOR_ID
          );

          if (!totpHint) {
            setError('TOTP認証情報が見つかりません。管理者に確認してください。');
            return;
          }

          setResolver(multiFactorResolver);
          setStage('challenge');
        } catch {
          setError('追加認証の準備に失敗しました。');
        }
      } else {
        setError('ログインに失敗しました。メールアドレスとパスワードを確認してください。');
      }
    } finally {
      setLoading(false);
    }
  };

  const handleEnrollment = async (e: FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);

    try {
      const user = auth.currentUser;

      if (!user || !secret) {
        throw new Error('認証情報がありません。最初からログインしてください。');
      }

      const assertion =
        TotpMultiFactorGenerator.assertionForEnrollment(secret, code);

      await multiFactor(user).enroll(assertion, 'SmartForm TOTP');

      await signOut(auth);

      setSecret(null);
      setQrCode('');
      setCode('');
      setPassword('');
      setStage('login');

      setMessage(
        'TOTP登録が完了しました。安全のため、もう一度ログインして6桁コードを入力してください。'
      );
    } catch {
      setError('登録に失敗しました。認証アプリの6桁コードを確認してください。');
    } finally {
      setLoading(false);
    }
  };

  const handleChallenge = async (e: FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);

    try {
      if (!resolver) {
        throw new Error('追加認証情報がありません。');
      }

      const totpHint = resolver.hints.find(
        (hint) => hint.factorId === TotpMultiFactorGenerator.FACTOR_ID
      );

      if (!totpHint) {
        throw new Error('TOTP認証情報が見つかりません。');
      }

      const assertion =
        TotpMultiFactorGenerator.assertionForSignIn(totpHint.uid, code);

      await resolver.resolveSignIn(assertion);

      router.replace('/');
    } catch {
      setError('認証コードが正しくありません。もう一度確認してください。');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-100 p-4">
      <div className="w-full max-w-md rounded-xl bg-white p-8 shadow-md">
        <div className="mb-6 text-center">
          <h1 className="text-2xl font-bold text-slate-800">SmartForm</h1>
          <p className="mt-1 text-sm text-slate-500">
            手書き報告書 OCR データベース
          </p>
        </div>

        {error && (
          <div className="mb-4 rounded-lg bg-red-50 p-3 text-sm text-red-600">
            {error}
          </div>
        )}

        {message && (
          <div className="mb-4 rounded-lg bg-blue-50 p-3 text-sm text-blue-700">
            {message}
          </div>
        )}

        {stage === 'login' && (
          <form onSubmit={handleLogin} className="space-y-4">
            <div>
              <label className="block text-sm font-medium text-slate-700">
                メールアドレス
              </label>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                autoComplete="email"
                className="mt-1 block w-full rounded-lg border border-slate-300 p-2.5 text-slate-900"
                placeholder="user@example.com"
              />
            </div>

            <div>
              <label className="block text-sm font-medium text-slate-700">
                パスワード
              </label>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                autoComplete="current-password"
                className="mt-1 block w-full rounded-lg border border-slate-300 p-2.5 text-slate-900"
                placeholder="パスワード"
              />
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-500 disabled:opacity-50"
            >
              {loading ? '確認中...' : 'ログイン'}
            </button>
          </form>
        )}

        {stage === 'enroll' && (
          <form onSubmit={handleEnrollment} className="space-y-4">
            <h2 className="text-lg font-semibold text-slate-800">
              認証アプリの登録
            </h2>

            <p className="text-sm text-slate-600">
              Google Authenticatorなどの認証アプリで、次のQRコードを読み取ってください。
            </p>

            {qrCode && (
              <div className="flex justify-center">
                <img
                  src={qrCode}
                  alt="TOTP登録用QRコード"
                  className="h-52 w-52"
                />
              </div>
            )}

            <label className="block text-sm font-medium text-slate-700">
              認証アプリに表示された6桁コード
            </label>

            <input
              type="text"
              inputMode="numeric"
              autoComplete="one-time-code"
              maxLength={6}
              pattern="[0-9]{6}"
              value={code}
              onChange={(e) => setCode(e.target.value.replace(/\D/g, ''))}
              required
              className="block w-full rounded-lg border border-slate-300 p-2.5 text-center text-xl tracking-widest text-slate-900"
              placeholder="123456"
            />

            <button
              type="submit"
              disabled={loading || code.length !== 6}
              className="w-full rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-50"
            >
              {loading ? '登録中...' : 'TOTPを登録する'}
            </button>
          </form>
        )}

        {stage === 'challenge' && (
          <form onSubmit={handleChallenge} className="space-y-4">
            <h2 className="text-lg font-semibold text-slate-800">
              2段階認証
            </h2>

            <p className="text-sm text-slate-600">
              認証アプリに表示されている6桁コードを入力してください。
            </p>

            <input
              type="text"
              inputMode="numeric"
              autoComplete="one-time-code"
              maxLength={6}
              pattern="[0-9]{6}"
              value={code}
              onChange={(e) => setCode(e.target.value.replace(/\D/g, ''))}
              required
              className="block w-full rounded-lg border border-slate-300 p-2.5 text-center text-xl tracking-widest text-slate-900"
              placeholder="123456"
            />

            <button
              type="submit"
              disabled={loading || code.length !== 6}
              className="w-full rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-50"
            >
              {loading ? '認証中...' : '認証してログイン'}
            </button>
          </form>
        )}
      </div>
    </div>
  );
}
