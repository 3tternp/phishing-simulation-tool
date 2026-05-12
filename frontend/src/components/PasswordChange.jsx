import { useState } from 'react';
import { api } from '../lib/api.js';

export function PasswordChange({ admin, onChanged }) {
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [error, setError] = useState('');

  async function submit(event) {
    event.preventDefault();
    setError('');
    if (newPassword !== confirmPassword) {
      setError('New password confirmation does not match.');
      return;
    }
    try {
      const updated = await api('/auth/change-password', {
        method: 'POST',
        body: JSON.stringify({
          current_password: currentPassword,
          new_password: newPassword
        })
      });
      onChanged(updated);
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <main className="login-shell">
      <section className="login-card">
        <p className="eyebrow">First login password change</p>
        <h1>Set a new admin password</h1>
        <p className="muted">{admin.email} must replace the bootstrap password before accessing campaigns.</p>
        <form className="stack" onSubmit={submit}>
          <label>Current password<input type="password" value={currentPassword} onChange={(event) => setCurrentPassword(event.target.value)} required minLength="12" maxLength="72" /></label>
          <label>New password<input type="password" value={newPassword} onChange={(event) => setNewPassword(event.target.value)} required minLength="12" maxLength="72" /></label>
          <label>Confirm new password<input type="password" value={confirmPassword} onChange={(event) => setConfirmPassword(event.target.value)} required minLength="12" maxLength="72" /></label>
          <button className="primary" type="submit">Change password and continue</button>
        </form>
        {error && <p className="error">{error}</p>}
      </section>
    </main>
  );
}
