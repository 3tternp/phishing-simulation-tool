import { useEffect, useMemo, useState } from 'react';
import { api } from '../lib/api.js';
import { clearDecoySecrets, recordSafeEvent } from '../lib/safeEvents.js';

export function TargetExperience() {
  const [context, setContext] = useState(null);
  const [status, setStatus] = useState('');
  const [error, setError] = useState('');
  const token = useMemo(() => new URLSearchParams(window.location.search).get('t') || '', []);
  const isReportPath = window.location.pathname.endsWith('/report');

  useEffect(() => {
    async function load() {
      try {
        const data = await api(`/target/context?t=${encodeURIComponent(token)}`);
        setContext(data);
        await recordSafeEvent(token, isReportPath ? 'reported' : 'page_visited', isReportPath ? 'report-link' : 'landing-page', {
          campaign_id: data.campaign_id
        });
      } catch (err) {
        setError(err.message);
      }
    }
    if (token) load();
  }, [token, isReportPath]);

  async function submitSimulation(event) {
    event.preventDefault();
    clearDecoySecrets(event.currentTarget);
    await recordSafeEvent(token, 'simulated_form_submitted', 'simulated-login-form', {
      page_type: context.landing_page.page_type
    });
    setStatus('Interaction recorded safely. No password, MFA code, token, or credential data was sent.');
  }

  async function completeTraining() {
    clearDecoySecrets();
    await recordSafeEvent(token, 'training_completed', 'training-complete');
    setStatus('Training complete. Thank you.');
  }

  if (error) {
    return <main className="target-shell"><section className="target-card"><h1>Simulation unavailable</h1><p>{error}</p></section></main>;
  }
  if (!context) {
    return <main className="target-shell"><section className="target-card"><h1>Loading simulation...</h1></section></main>;
  }

  const page = context.landing_page;
  return (
    <main className="target-shell">
      <section className="target-card">
        <p className="eyebrow">{context.campaign_name}</p>
        <h1>{isReportPath ? 'Report received' : page.title}</h1>
        <p>{isReportPath ? 'You chose the safe reporting path for this controlled simulation.' : page.body}</p>

        {page.page_type === 'simulated_login' && !isReportPath && (
          <form className="sim-form" onSubmit={submitSimulation} autoComplete="off">
            <label>Email<input value="simulation@example.test" readOnly /></label>
            <label>Simulated password field<input type="password" autoComplete="new-password" data-decoy-secret aria-describedby="safe-note" /></label>
            <p id="safe-note" className="safe-note">This field is a decoy. It is cleared in the browser before a safe event is sent.</p>
            <button className="primary">{page.button_label}</button>
          </form>
        )}

        <div className="training">
          <h2>Awareness notes</h2>
          <p>{page.training_markdown || 'Pause, inspect the sender and link destination, and report suspicious messages through approved channels.'}</p>
          <button className="secondary" onClick={completeTraining}>Mark training complete</button>
        </div>
        {status && <div className="notice">{status}</div>}
      </section>
    </main>
  );
}
