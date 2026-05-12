const state = {
  campaigns: [],
  recipients: [],
  events: [],
  selectedCampaignId: ''
};

const selectors = {
  statsGrid: document.querySelector('#statsGrid'),
  campaignForm: document.querySelector('#campaignForm'),
  campaignSelect: document.querySelector('#campaignSelect'),
  recipientForm: document.querySelector('#recipientForm'),
  recipientRows: document.querySelector('#recipientRows'),
  reportGrid: document.querySelector('#reportGrid'),
  eventList: document.querySelector('#eventList'),
  exportLink: document.querySelector('#exportLink'),
  markDeliveredButton: document.querySelector('#markDeliveredButton'),
  toast: document.querySelector('#toast')
};

function escapeHtml(value) {
  return String(value ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

function showToast(message) {
  selectors.toast.textContent = message;
  selectors.toast.classList.add('show');
  window.clearTimeout(showToast.timeout);
  showToast.timeout = window.setTimeout(() => selectors.toast.classList.remove('show'), 3200);
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: {
      'content-type': 'application/json',
      ...(options.headers || {})
    },
    ...options
  });
  const text = await response.text();
  const payload = text ? JSON.parse(text) : null;
  if (!response.ok) {
    throw new Error(payload?.error || `Request failed: ${response.status}`);
  }
  return payload;
}

function parseRecipients(csv) {
  return csv
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line) => {
      const [name, email, department] = line.split(',').map((value) => value?.trim());
      return { name, email, department };
    });
}

function selectedCampaign() {
  return state.campaigns.find((campaign) => campaign.id === state.selectedCampaignId) || state.campaigns[0];
}

function linkFor(path) {
  return `${window.location.origin}${path}`;
}

function recipientLinks(campaign, recipient) {
  const token = encodeURIComponent(recipient.token);
  return {
    mail: linkFor(`/mail/${encodeURIComponent(campaign.id)}/${encodeURIComponent(recipient.id)}?token=${token}`),
    click: linkFor(`/landing/${encodeURIComponent(campaign.id)}/${encodeURIComponent(recipient.id)}?token=${token}`),
    report: linkFor(`/report/${encodeURIComponent(campaign.id)}/${encodeURIComponent(recipient.id)}?token=${token}`)
  };
}

function renderStats(summary) {
  const selected = selectedCampaign();
  const stats = selected?.stats || { rates: {}, unique: {}, recipients: 0 };
  const cards = [
    ['Campaigns', summary.totals.campaigns],
    ['Recipients', stats.recipients],
    ['Click rate', `${stats.rates.click || 0}%`],
    ['Report rate', `${stats.rates.report || 0}%`]
  ];

  selectors.statsGrid.innerHTML = cards
    .map(([label, value]) => `<article class="stat-card"><span>${label}</span><strong>${value}</strong></article>`)
    .join('');
}

function renderCampaignSelect() {
  selectors.campaignSelect.innerHTML = state.campaigns
    .map((campaign) => `<option value="${escapeHtml(campaign.id)}">${escapeHtml(campaign.name)}</option>`)
    .join('');
  selectors.campaignSelect.value = state.selectedCampaignId;
}

function renderRecipients() {
  const campaign = selectedCampaign();
  if (!campaign) {
    selectors.recipientRows.innerHTML = '<tr><td colspan="4">Create a campaign first.</td></tr>';
    return;
  }

  const rows = state.recipients.filter((recipient) => recipient.campaignId === campaign.id);
  if (!rows.length) {
    selectors.recipientRows.innerHTML = '<tr><td colspan="4">No recipients yet.</td></tr>';
    return;
  }

  selectors.recipientRows.innerHTML = rows
    .map((recipient) => {
      const links = recipientLinks(campaign, recipient);
      return `<tr>
        <td>${escapeHtml(recipient.name)}</td>
        <td>${escapeHtml(recipient.email)}</td>
        <td>${escapeHtml(recipient.department)}</td>
        <td>
          <div class="link-actions">
            <a class="secondary-button" href="${escapeHtml(links.mail)}" target="_blank" rel="noreferrer">Preview</a>
            <a class="secondary-button" href="${escapeHtml(links.click)}" target="_blank" rel="noreferrer">Click path</a>
            <a class="secondary-button" href="${escapeHtml(links.report)}" target="_blank" rel="noreferrer">Report path</a>
          </div>
        </td>
      </tr>`;
    })
    .join('');
}

function renderReport() {
  const campaign = selectedCampaign();
  if (!campaign) {
    selectors.reportGrid.innerHTML = '';
    selectors.eventList.innerHTML = '';
    selectors.exportLink.removeAttribute('href');
    return;
  }

  const stats = campaign.stats;
  const metrics = [
    ['Delivered', stats.unique.delivered || 0],
    ['Opened', `${stats.rates.open || 0}%`],
    ['Clicked', `${stats.rates.click || 0}%`],
    ['Reported', `${stats.rates.report || 0}%`]
  ];

  selectors.reportGrid.innerHTML = metrics
    .map(([label, value]) => `<article class="metric"><strong>${value}</strong><span>${label}</span></article>`)
    .join('');

  const campaignEvents = state.events.filter((event) => event.campaignId === campaign.id).slice(0, 40);
  selectors.eventList.innerHTML = campaignEvents.length
    ? campaignEvents
        .map((event) => {
          const recipient = state.recipients.find((item) => item.id === event.recipientId);
          const time = new Date(event.timestamp).toLocaleString();
          return `<article class="event-row">
            <span class="pill">${escapeHtml(event.type)}</span>
            <span>${escapeHtml(recipient?.name || event.recipientId)}</span>
            <span class="muted">${escapeHtml(time)}</span>
          </article>`;
        })
        .join('')
    : '<p class="muted">No events for this campaign yet.</p>';

  selectors.exportLink.href = `/api/export/${encodeURIComponent(campaign.id)}`;
}

function render(summary) {
  renderStats(summary);
  renderCampaignSelect();
  renderRecipients();
  renderReport();
}

async function refresh() {
  const [summary, recipients, events] = await Promise.all([
    api('/api/summary'),
    api('/api/recipients'),
    api('/api/events')
  ]);

  state.campaigns = summary.campaigns;
  state.recipients = recipients;
  state.events = events;

  if (!state.selectedCampaignId && state.campaigns.length) {
    state.selectedCampaignId = state.campaigns[0].id;
  }
  if (!state.campaigns.some((campaign) => campaign.id === state.selectedCampaignId)) {
    state.selectedCampaignId = state.campaigns[0]?.id || '';
  }

  render(summary);
}

selectors.campaignForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  const form = new FormData(selectors.campaignForm);

  try {
    const campaign = await api('/api/campaigns', {
      method: 'POST',
      body: JSON.stringify({
        name: form.get('name'),
        objective: form.get('objective'),
        template: {
          sender: form.get('sender'),
          subject: form.get('subject'),
          body: form.get('body')
        },
        landing: {
          guidance: form.get('guidance')
        }
      })
    });
    state.selectedCampaignId = campaign.id;
    await refresh();
    showToast('Campaign created.');
  } catch (error) {
    showToast(error.message);
  }
});

selectors.recipientForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  const campaign = selectedCampaign();
  if (!campaign) return;

  const form = new FormData(selectors.recipientForm);
  const recipients = parseRecipients(form.get('recipients'));

  try {
    const created = await api('/api/recipients', {
      method: 'POST',
      body: JSON.stringify({
        campaignId: campaign.id,
        authorized: form.get('authorized') === 'on',
        recipients
      })
    });
    await refresh();
    showToast(`${created.length} recipient(s) added.`);
  } catch (error) {
    showToast(error.message);
  }
});

selectors.campaignSelect.addEventListener('change', async (event) => {
  state.selectedCampaignId = event.target.value;
  await refresh();
});

selectors.markDeliveredButton.addEventListener('click', async () => {
  const campaign = selectedCampaign();
  if (!campaign) return;

  const recipients = state.recipients.filter((recipient) => recipient.campaignId === campaign.id);
  try {
    await Promise.all(
      recipients.map((recipient) =>
        api('/api/events', {
          method: 'POST',
          body: JSON.stringify({
            campaignId: campaign.id,
            recipientId: recipient.id,
            type: 'delivered',
            metadata: { source: 'manual-dashboard' }
          })
        })
      )
    );
    await refresh();
    showToast(`Marked ${recipients.length} recipient(s) delivered.`);
  } catch (error) {
    showToast(error.message);
  }
});

refresh().catch((error) => showToast(error.message));
