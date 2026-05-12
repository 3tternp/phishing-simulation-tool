import { useEffect, useState } from 'react';
import QRCode from 'qrcode';
import { api, oidcLoginUrl, setAccessToken } from '../lib/api.js';

export function Login({ onLogin }) {
  const [email, setEmail] = useState('admin@example.test');
  const [password, setPassword] = useState('');
  const [challenge, setChallenge] = useState('');
  const [mfaUri, setMfaUri] = useState('');
  const [code, setCode] = useState('');
  const [error, setError] = useState('');
  const [providers, setProviders] = useState({ local: true, entra: false, google: false });
  const [qrDataUrl, setQrDataUrl] = useState('');

  useEffect(() => {
    api('/auth/providers')
      .then(setProviders)
      .catch(() => setProviders({ local: true, entra: false, google: false }));
  }, []);

  useEffect(() => {
    if (!mfaUri) {
      setQrDataUrl('');
      return;
    }
    QRCode.toDataURL(mfaUri, { margin: 2, width: 220 })
      .then(setQrDataUrl)
      .catch(() => setQrDataUrl(''));
  }, [mfaUri]);

  async function startLocal(event) {
    event.preventDefault();
    setError('');
    try {
      const result = await api('/auth/local/start', {
        method: 'POST',
        body: JSON.stringify({ email, password })
      });
      setChallenge(result.challenge_id);
      setMfaUri(result.mfa_setup_uri || '');
    } catch (err) {
      setError(err.message);
    }
  }

  async function verifyMfa(event) {
    event.preventDefault();
    setError('');
    try {
      const result = await api('/auth/local/verify', {
        method: 'POST',
        body: JSON.stringify({ challenge_id: challenge, code })
      });
      setAccessToken(result.access_token);
      onLogin(result.admin);
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <main className="login-shell">
      <section className="login-card">
        <p className="eyebrow">Authorized administrators only</p>
        <h1>Security awareness command center</h1>
        <p className="muted">Sign in with Microsoft Entra ID, Google Workspace, or local MFA. Target credentials are never collected by this platform.</p>

        {!challenge ? (
          <form className="stack" onSubmit={startLocal}>
            <label>Email<input value={email} onChange={(event) => setEmail(event.target.value)} /></label>
            <label>Password<input type="password" value={password} onChange={(event) => setPassword(event.target.value)} /></label>
            <button className="primary" type="submit">Continue with local MFA</button>
          </form>
        ) : (
          <form className="stack" onSubmit={verifyMfa}>
            {mfaUri && (
              <div className="notice">
                <strong>First login MFA setup</strong>
                <span>Scan this QR code with an authenticator app, then enter the current 6-digit code.</span>
                {qrDataUrl && <img className="mfa-qr" src={qrDataUrl} alt="Authenticator QR code" />}
                <code>{mfaUri}</code>
              </div>
            )}
            <label>Authenticator code<input value={code} onChange={(event) => setCode(event.target.value)} inputMode="numeric" /></label>
            <button className="primary" type="submit">Verify MFA</button>
          </form>
        )}

        <div className="split-actions">
          {providers.entra ? (
            <a className="secondary" href={oidcLoginUrl('entra')}>Microsoft Entra ID</a>
          ) : (
            <span className="secondary disabled">Microsoft Entra ID not configured</span>
          )}
          {providers.google ? (
            <a className="secondary" href={oidcLoginUrl('google')}>Google Workspace</a>
          ) : (
            <span className="secondary disabled">Google Workspace not configured</span>
          )}
        </div>
        {error && <p className="error">{error}</p>}
      </section>
    </main>
  );
}
