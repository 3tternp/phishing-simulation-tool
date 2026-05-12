import { useEffect, useMemo, useState } from 'react';
import { Login } from '../components/Login.jsx';
import { PasswordChange } from '../components/PasswordChange.jsx';
import { api, reportUrl, setAccessToken } from '../lib/api.js';

const defaultEmailBody = `Hello {{target_name}},

This is an authorized security awareness exercise for {{department}}.

Open the training page: {{target_url}}

If this looks suspicious, report it safely: {{report_url}}

Security Awareness Team`;

export function AdminApp() {
  const [admin, setAdmin] = useState(null);
  const [campaigns, setCampaigns] = useState([]);
  const [templates, setTemplates] = useState([]);
  const [landingPages, setLandingPages] = useState([]);
  const [targets, setTargets] = useState([]);
  const [targetStatuses, setTargetStatuses] = useState([]);
  const [events, setEvents] = useState([]);
  const [metrics, setMetrics] = useState(null);
  const [selectedCampaignId, setSelectedCampaignId] = useState('');
  const [message, setMessage] = useState('');
  const [lastStatusRefresh, setLastStatusRefresh] = useState(null);

  const selectedCampaign = useMemo(
    () => campaigns.find((campaign) => campaign.id === selectedCampaignId) || campaigns[0],
    [campaigns, selectedCampaignId]
  );

  async function loadAll() {
    const me = await api('/auth/me');
    setAdmin(me);
    if (me.must_change_password) {
      setCampaigns([]);
      setTemplates([]);
      setLandingPages([]);
      setTargets([]);
      setTargetStatuses([]);
      setEvents([]);
      setMetrics(null);
      return;
    }
    const [campaignData, templateData, pageData] = await Promise.all([
      api('/campaigns'),
      api('/templates/email'),
      api('/landing-pages')
    ]);
    setCampaigns(campaignData);
    setTemplates(templateData);
    setLandingPages(pageData);
    const campaignId = selectedCampaignId || campaignData[0]?.id || '';
    setSelectedCampaignId(campaignId);
    if (campaignId) {
      const [targetData, eventData, metricData] = await Promise.all([
        api(`/targets/${campaignId}`),
        api(`/events?campaign_id=${campaignId}`),
        api(`/campaigns/${campaignId}/metrics`)
      ]);
      setTargets(targetData);
      setEvents(eventData);
      setMetrics(metricData);
      await refreshTargetStatuses(campaignId);
    }
  }

  async function refreshTargetStatuses(campaignId = selectedCampaignId) {
    if (!campaignId) return;
    const rows = await api(`/targets/${campaignId}/statuses`);
    setTargetStatuses(rows);
    setLastStatusRefresh(new Date());
  }

  useEffect(() => {
    loadAll().catch(() => setAdmin(null));
  }, []);

  useEffect(() => {
    if (admin && selectedCampaignId) {
      loadAll().catch((err) => setMessage(err.message));
    }
  }, [selectedCampaignId]);

  useEffect(() => {
    if (!admin || admin.must_change_password || !selectedCampaignId) return undefined;
    const timer = window.setInterval(() => {
      refreshTargetStatuses(selectedCampaignId).catch((err) => setMessage(err.message));
    }, 60 * 60 * 1000);
    return () => window.clearInterval(timer);
  }, [admin, selectedCampaignId]);

  if (!admin) {
    return <Login onLogin={(user) => { setAdmin(user); loadAll().catch((err) => setMessage(err.message)); }} />;
  }

  if (admin.must_change_password) {
    return <PasswordChange admin={admin} onChanged={(updated) => { setAdmin(updated); loadAll().catch((err) => setMessage(err.message)); }} />;
  }

  async function createTemplate(event) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    await api('/templates/email', {
      method: 'POST',
      body: JSON.stringify({
        name: form.get('name'),
        sender_name: form.get('sender_name'),
        sender_email: form.get('sender_email'),
        subject: form.get('subject'),
        body_text: form.get('body_text'),
        body_html: form.get('body_html')
      })
    });
    event.currentTarget.reset();
    setMessage('Email template created.');
    await loadAll();
  }

  async function createLanding(event) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    await api('/landing-pages', {
      method: 'POST',
      body: JSON.stringify({
        name: form.get('name'),
        page_type: form.get('page_type'),
        title: form.get('title'),
        body: form.get('body'),
        button_label: form.get('button_label'),
        training_markdown: form.get('training_markdown')
      })
    });
    event.currentTarget.reset();
    setMessage('Landing page created.');
    await loadAll();
  }

  async function createCampaign(event) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const campaign = await api('/campaigns', {
      method: 'POST',
      body: JSON.stringify({
        name: form.get('name'),
        description: form.get('description'),
        email_template_id: form.get('email_template_id'),
        landing_page_id: form.get('landing_page_id'),
        retention_days: Number(form.get('retention_days') || 180)
      })
    });
    setSelectedCampaignId(campaign.id);
    setMessage('Campaign created.');
    await loadAll();
  }

  async function transitionCampaign(action) {
    if (!selectedCampaign) return;
    const note = `${action} requested from admin dashboard`;
    await api(`/campaigns/${selectedCampaign.id}/${action}`, {
      method: 'POST',
      body: action === 'send' ? undefined : JSON.stringify({ note })
    });
    setMessage(`Campaign ${action.replace('-', ' ')} complete.`);
    await loadAll();
  }

  async function importTargets(event) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    form.set('authorized_scope', form.get('authorized_scope') === 'on' ? 'true' : 'false');
    const result = await api(`/targets/${selectedCampaign.id}/import`, {
      method: 'POST',
      body: form,
      headers: {}
    });
    setMessage(`Imported ${result.created} target(s), skipped ${result.skipped_duplicates}.`);
    await loadAll();
  }

  async function addManualTarget(event) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const target = await api(`/targets/${selectedCampaign.id}/manual`, {
      method: 'POST',
      body: JSON.stringify({
        email: form.get('email'),
        display_name: form.get('display_name'),
        department: form.get('department'),
        authorized_scope: form.get('authorized_scope') === 'on'
      })
    });
    event.currentTarget.reset();
    setMessage(`Added target ${target.email}.`);
    await loadAll();
  }

  async function createWebhook(event) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    await api('/webhooks', {
      method: 'POST',
      body: JSON.stringify({
        name: form.get('name'),
        url: form.get('url'),
        secret: form.get('secret'),
        event_filter: String(form.get('event_filter') || '').split(',').map((item) => item.trim()).filter(Boolean),
        active: true
      })
    });
    event.currentTarget.reset();
    setMessage('Webhook created.');
  }

  async function logout() {
    await api('/auth/logout', { method: 'POST', body: '{}' }).catch(() => {});
    setAccessToken('');
    setAdmin(null);
  }

  return (
    <div className="admin-shell">
      <header className="hero">
        <div>
          <p className="eyebrow">Safe phishing simulation</p>
          <h1>Campaign operations</h1>
          <p>RBAC, approvals, imports, reports, audit trails, SIEM webhooks, and safe target telemetry. No target passwords, MFA codes, OAuth tokens, cookies, or credentials are collected.</p>
        </div>
        <aside>
          <strong>{admin.display_name}</strong>
          <span>{admin.email}</span>
          <span className="pill">{admin.role}</span>
          <button className="secondary" onClick={logout}>Logout</button>
        </aside>
      </header>

      {message && <div className="toast-inline">{message}</div>}

      <section className="metric-grid">
        <article><span>Campaigns</span><strong>{campaigns.length}</strong></article>
        <article><span>Targets</span><strong>{metrics?.targets || 0}</strong></article>
        <article><span>Click rate</span><strong>{metrics?.rates?.email_clicked || 0}%</strong></article>
        <article><span>Report rate</span><strong>{metrics?.rates?.reported || 0}%</strong></article>
      </section>

      <main className="grid">
        <section className="panel wide delivery-panel">
          <div>
            <p className="eyebrow">Delivery</p>
            <h2>Send campaign emails</h2>
            <p className="muted">Emails are queued only after the campaign is approved. If SMTP or Microsoft Graph is not configured, the worker runs in dry-run mode and records send events without external delivery.</p>
          </div>
          <div className="delivery-actions">
            <select value={selectedCampaign?.id || ''} onChange={(event) => setSelectedCampaignId(event.target.value)}>
              {campaigns.map((campaign) => <option key={campaign.id} value={campaign.id}>{campaign.name}</option>)}
            </select>
            <span className="pill">{selectedCampaign?.status || 'no campaign'}</span>
            <button className="secondary" disabled={!selectedCampaign || selectedCampaign.status !== 'draft'} onClick={() => transitionCampaign('submit-approval')}>Submit approval</button>
            <button className="secondary" disabled={!selectedCampaign || selectedCampaign.status !== 'pending_approval'} onClick={() => transitionCampaign('approve')}>Approve campaign</button>
            <button className="primary" disabled={!selectedCampaign || selectedCampaign.status !== 'approved'} onClick={() => transitionCampaign('send')}>Send campaign emails</button>
          </div>
        </section>

        <section className="panel">
          <h2>Email template</h2>
          <form className="stack" onSubmit={createTemplate}>
            <input name="name" placeholder="Template name" defaultValue="Quarterly awareness message" required />
            <input name="sender_name" placeholder="Sender name" defaultValue="Security Awareness Team" required />
            <input name="sender_email" placeholder="Sender email" defaultValue="security-awareness@example.test" required />
            <input name="subject" placeholder="Subject" defaultValue="Authorized security awareness exercise" required />
            <textarea name="body_text" rows="8" defaultValue={defaultEmailBody} required />
            <textarea name="body_html" rows="4" placeholder="Optional HTML body. Use {{target_url}}, {{report_url}}, {{open_pixel_url}}." />
            <button className="primary">Create template</button>
          </form>
        </section>

        <section className="panel">
          <h2>Landing page</h2>
          <form className="stack" onSubmit={createLanding}>
            <input name="name" placeholder="Landing page name" defaultValue="Simulated login awareness page" required />
            <select name="page_type" defaultValue="simulated_login">
              <option value="training">Training page</option>
              <option value="simulated_login">Simulated login page</option>
            </select>
            <input name="title" defaultValue="Security awareness checkpoint" required />
            <textarea name="body" rows="5" defaultValue="This is a controlled simulation. The form below records only safe interaction events and clears password-like fields before any event is sent." required />
            <input name="button_label" defaultValue="Continue" required />
            <textarea name="training_markdown" rows="4" defaultValue="Look for unexpected context, sender mismatch, unusual urgency, and links that do not match the expected domain." />
            <button className="primary">Create landing page</button>
          </form>
        </section>

        <section className="panel">
          <h2>Campaign</h2>
          <form className="stack" onSubmit={createCampaign}>
            <input name="name" placeholder="Campaign name" defaultValue="Quarterly Internal Awareness Drill" required />
            <textarea name="description" rows="3" defaultValue="Authorized internal awareness campaign for measuring report and click behavior." />
            <select name="email_template_id" required>
              <option value="">Select email template</option>
              {templates.map((template) => <option key={template.id} value={template.id}>{template.name}</option>)}
            </select>
            <select name="landing_page_id" required>
              <option value="">Select landing page</option>
              {landingPages.map((page) => <option key={page.id} value={page.id}>{page.name}</option>)}
            </select>
            <input name="retention_days" type="number" min="7" max="730" defaultValue="180" />
            <button className="primary">Create campaign</button>
          </form>
        </section>

        <section className="panel">
          <h2>Selected campaign</h2>
          <select value={selectedCampaign?.id || ''} onChange={(event) => setSelectedCampaignId(event.target.value)}>
            {campaigns.map((campaign) => <option key={campaign.id} value={campaign.id}>{campaign.name}</option>)}
          </select>
          {selectedCampaign && (
            <div className="stack top-gap">
              <span className="pill">{selectedCampaign.status}</span>
              <button className="secondary" onClick={() => transitionCampaign('submit-approval')}>Submit approval</button>
              <button className="secondary" onClick={() => transitionCampaign('approve')}>Approve</button>
              <button className="primary" onClick={() => transitionCampaign('send')}>Send campaign emails</button>
              <a className="secondary" href={reportUrl(`/reports/campaigns/${selectedCampaign.id}.csv`)}>CSV report</a>
              <a className="secondary" href={reportUrl(`/reports/campaigns/${selectedCampaign.id}.pdf`)}>PDF report</a>
              <a className="secondary" href={reportUrl(`/targets/${selectedCampaign.id}/delivery-links.csv`)}>Delivery links CSV</a>
            </div>
          )}
        </section>

        <section className="panel">
          <h2>Targets</h2>
          <form className="stack" onSubmit={addManualTarget}>
            <p className="muted">Add one authorized target manually.</p>
            <input name="display_name" placeholder="Display name" required />
            <input name="email" type="email" placeholder="user@example.com" required />
            <input name="department" placeholder="Department" />
            <label className="check"><input type="checkbox" name="authorized_scope" required /> I confirm this target is authorized for this internal exercise.</label>
            <button className="primary" disabled={!selectedCampaign}>Add manual target</button>
          </form>
          <hr className="soft-divider" />
          <form className="stack" onSubmit={importTargets}>
            <p className="muted">Bulk upload CSV/XLSX with columns: name, email, department.</p>
            <input type="file" name="file" accept=".csv,.xlsx" required />
            <label className="check"><input type="checkbox" name="authorized_scope" required /> I confirm these targets are authorized for this internal exercise.</label>
            <button className="primary" disabled={!selectedCampaign}>Import CSV/XLSX</button>
          </form>
          <div className="list">
            {targets.slice(0, 8).map((target) => <span key={target.id}>{target.display_name} · {target.email}</span>)}
          </div>
        </section>

        <section className="panel">
          <h2>SIEM webhook</h2>
          <form className="stack" onSubmit={createWebhook}>
            <input name="name" placeholder="Splunk / Sentinel / SOAR webhook" required />
            <input name="url" placeholder="https://siem.example.test/webhook" required />
            <input name="secret" placeholder="HMAC secret, 24+ chars" minLength="24" required />
            <input name="event_filter" placeholder="Optional comma list: email_clicked,reported" />
            <button className="primary">Create webhook</button>
          </form>
        </section>

        <section className="panel wide">
          <div className="section-row">
            <div>
              <h2>Target status</h2>
              <p className="muted">Auto-refreshes every 1 hour. Use refresh now after testing links.</p>
            </div>
            <div className="split-actions">
              <button className="secondary" onClick={() => refreshTargetStatuses()}>Refresh now</button>
              <span className="muted">Last refresh: {lastStatusRefresh ? lastStatusRefresh.toLocaleString() : 'not loaded'}</span>
            </div>
          </div>
          <div className="status-table">
            <article className="status-header"><span>Target</span><span>Email sent</span><span>Link clicked</span><span>Reported</span><span>Awareness</span><span>Last event</span></article>
            {targetStatuses.length ? targetStatuses.map((row) => (
              <article key={row.target_id}>
                <span>{row.display_name}<small>{row.email}</small></span>
                <StatusPill active={row.email_sent} label={row.email_sent ? 'Sent' : 'Pending'} />
                <StatusPill active={row.link_clicked} label={row.link_clicked ? 'Clicked' : 'Not clicked'} />
                <StatusPill active={row.reported} label={row.reported ? 'Reported' : 'No report'} />
                <StatusPill active={row.awareness_completed} label={row.awareness_completed ? 'Complete' : 'Incomplete'} />
                <span>{row.last_event_type || 'none'}<small>{row.last_event_at ? new Date(row.last_event_at).toLocaleString() : ''}</small></span>
              </article>
            )) : <p className="muted">No target status yet. Add or import targets first.</p>}
          </div>
        </section>

        <section className="panel wide">
          <h2>Recent safe events</h2>
          <div className="event-table">
            {events.map((event) => <article key={event.id}><span className="pill">{event.event_type}</span><span>{event.target_id || 'target'}</span><time>{new Date(event.created_at).toLocaleString()}</time></article>)}
          </div>
        </section>
      </main>
    </div>
  );
}

function StatusPill({ active, label }) {
  return <span className={active ? 'status-pill active' : 'status-pill'}>{label}</span>;
}
