const crypto = require('crypto');
const fs = require('fs/promises');
const http = require('http');
const path = require('path');
const { URL } = require('url');

const PORT = Number(process.env.PORT || 4000);
const ROOT_DIR = __dirname;
const PUBLIC_DIR = path.join(ROOT_DIR, 'public');
const DATA_DIR = path.join(ROOT_DIR, 'data');
const DB_FILE = path.join(DATA_DIR, 'db.json');
const MAX_BODY_BYTES = 1024 * 1024;

const EVENT_TYPES = new Set(['delivered', 'open', 'click', 'reported', 'trained']);
const STATIC_TYPES = {
  '.css': 'text/css; charset=utf-8',
  '.html': 'text/html; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml; charset=utf-8',
  '.txt': 'text/plain; charset=utf-8'
};

const BLOCKED_CONTENT_PATTERNS = [
  /password/i,
  /credential/i,
  /one[-\s]?time pass(code)?/i,
  /\bmfa\b/i,
  /\botp\b/i,
  /ssn|social security/i,
  /credit card/i,
  /bank account/i,
  /wire transfer/i,
  /gift card/i,
  /seed phrase|crypto wallet/i
];

const transparentGif = Buffer.from(
  'R0lGODlhAQABAPAAAP///wAAACH5BAAAAAAALAAAAAABAAEAAAICRAEAOw==',
  'base64'
);

function createEmptyDb() {
  return {
    campaigns: [],
    recipients: [],
    events: []
  };
}

async function ensureDb() {
  await fs.mkdir(DATA_DIR, { recursive: true });
  try {
    await fs.access(DB_FILE);
  } catch {
    await writeDb(createEmptyDb());
  }
}

async function readDb() {
  await ensureDb();
  const raw = await fs.readFile(DB_FILE, 'utf8');
  return JSON.parse(raw);
}

async function writeDb(db) {
  await fs.mkdir(DATA_DIR, { recursive: true });
  await fs.writeFile(DB_FILE, `${JSON.stringify(db, null, 2)}\n`, 'utf8');
}

function createId(prefix) {
  return `${prefix}-${crypto.randomBytes(6).toString('hex')}`;
}

function createToken() {
  return crypto.randomBytes(18).toString('base64url');
}

function hashIp(req) {
  const ip = req.socket.remoteAddress || 'unknown';
  return crypto.createHash('sha256').update(`local-simulation:${ip}`).digest('hex').slice(0, 16);
}

function escapeHtml(value) {
  return String(value || '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

function send(res, status, body, contentType = 'text/plain; charset=utf-8', headers = {}) {
  res.writeHead(status, {
    'content-type': contentType,
    'x-content-type-options': 'nosniff',
    ...headers
  });
  res.end(body);
}

function sendJson(res, status, payload) {
  send(res, status, JSON.stringify(payload, null, 2), 'application/json; charset=utf-8');
}

function sendError(res, status, message, details) {
  sendJson(res, status, { error: message, details });
}

async function parseJsonBody(req) {
  const chunks = [];
  let size = 0;

  for await (const chunk of req) {
    size += chunk.length;
    if (size > MAX_BODY_BYTES) {
      throw Object.assign(new Error('Request body is too large'), { status: 413 });
    }
    chunks.push(chunk);
  }

  if (!chunks.length) return {};

  try {
    return JSON.parse(Buffer.concat(chunks).toString('utf8'));
  } catch {
    throw Object.assign(new Error('Invalid JSON body'), { status: 400 });
  }
}

function normalizeText(value, fallback = '') {
  const text = String(value || '').trim();
  return text || fallback;
}

function validateSimulationContent(fields) {
  const joined = Object.values(fields).filter(Boolean).join('\n');
  const match = BLOCKED_CONTENT_PATTERNS.find((pattern) => pattern.test(joined));
  if (!match) return null;

  return 'Campaign content must not request secrets, payments, banking details, MFA codes, or credential-like data.';
}

function requireSafeRecipient(recipient) {
  const email = normalizeText(recipient.email).toLowerCase();
  const name = normalizeText(recipient.name, email);

  if (!email || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
    return { error: `Invalid recipient email: ${recipient.email || '(blank)'}` };
  }

  return {
    value: {
      id: createId('rec'),
      name,
      email,
      department: normalizeText(recipient.department, 'Unassigned'),
      authorized: true,
      token: createToken()
    }
  };
}

function getBaseUrl(req) {
  const host = req.headers.host || `127.0.0.1:${PORT}`;
  const proto = req.headers['x-forwarded-proto'] || 'http';
  return `${proto}://${host}`;
}

function buildRecipientLinks(req, campaign, recipient) {
  const baseUrl = getBaseUrl(req);
  const token = encodeURIComponent(recipient.token);
  return {
    mailUrl: `${baseUrl}/mail/${encodeURIComponent(campaign.id)}/${encodeURIComponent(recipient.id)}?token=${token}`,
    clickUrl: `${baseUrl}/landing/${encodeURIComponent(campaign.id)}/${encodeURIComponent(recipient.id)}?token=${token}`,
    reportUrl: `${baseUrl}/report/${encodeURIComponent(campaign.id)}/${encodeURIComponent(recipient.id)}?token=${token}`,
    openUrl: `${baseUrl}/track/open/${encodeURIComponent(campaign.id)}/${encodeURIComponent(recipient.id)}.gif?token=${token}`,
    completeUrl: `${baseUrl}/complete/${encodeURIComponent(campaign.id)}/${encodeURIComponent(recipient.id)}?token=${token}`
  };
}

function replaceTemplate(template, campaign, recipient, links, html = false) {
  const replacements = {
    '{{name}}': recipient.name,
    '{{email}}': recipient.email,
    '{{department}}': recipient.department,
    '{{campaignName}}': campaign.name,
    '{{trackingLink}}': html
      ? `<a href="${escapeHtml(links.clickUrl)}">Open training page</a>`
      : links.clickUrl,
    '{{reportLink}}': html
      ? `<a href="${escapeHtml(links.reportUrl)}">Report this simulation</a>`
      : links.reportUrl
  };

  let output = html ? escapeHtml(template) : String(template || '');
  for (const [key, value] of Object.entries(replacements)) {
    output = output.replaceAll(key, html && !key.includes('Link') ? escapeHtml(value) : value);
  }
  return html ? output.replaceAll('\n', '<br>') : output;
}

function campaignStats(db, campaignId) {
  const recipients = db.recipients.filter((recipient) => recipient.campaignId === campaignId);
  const events = db.events.filter((event) => event.campaignId === campaignId);
  const byType = Object.fromEntries([...EVENT_TYPES].map((type) => [type, 0]));
  const unique = Object.fromEntries([...EVENT_TYPES].map((type) => [type, new Set()]));

  for (const event of events) {
    if (!EVENT_TYPES.has(event.type)) continue;
    byType[event.type] += 1;
    unique[event.type].add(event.recipientId);
  }

  const recipientCount = recipients.length || 1;
  return {
    recipients: recipients.length,
    events: events.length,
    counts: byType,
    unique: Object.fromEntries(Object.entries(unique).map(([type, set]) => [type, set.size])),
    rates: {
      open: Math.round((unique.open.size / recipientCount) * 100),
      click: Math.round((unique.click.size / recipientCount) * 100),
      report: Math.round((unique.reported.size / recipientCount) * 100),
      training: Math.round((unique.trained.size / recipientCount) * 100)
    }
  };
}

function summarizeDb(db) {
  return {
    campaigns: db.campaigns.map((campaign) => ({
      ...campaign,
      stats: campaignStats(db, campaign.id)
    })),
    totals: {
      campaigns: db.campaigns.length,
      recipients: db.recipients.length,
      events: db.events.length
    },
    recentEvents: db.events.slice(-25).reverse()
  };
}

async function logEvent(req, db, campaignId, recipientId, type, metadata = {}) {
  if (!EVENT_TYPES.has(type)) {
    throw Object.assign(new Error(`Unsupported event type: ${type}`), { status: 400 });
  }

  const campaign = db.campaigns.find((item) => item.id === campaignId);
  const recipient = db.recipients.find((item) => item.id === recipientId && item.campaignId === campaignId);
  if (!campaign || !recipient) {
    throw Object.assign(new Error('Campaign or recipient not found'), { status: 404 });
  }

  const event = {
    id: createId('evt'),
    campaignId,
    recipientId,
    type,
    timestamp: new Date().toISOString(),
    ipHash: hashIp(req),
    userAgent: String(req.headers['user-agent'] || 'unknown').slice(0, 160),
    metadata
  };
  db.events.push(event);
  await writeDb(db);
  return event;
}

function findAuthorizedTarget(db, campaignId, recipientId, token) {
  const campaign = db.campaigns.find((item) => item.id === campaignId);
  const recipient = db.recipients.find((item) => item.id === recipientId && item.campaignId === campaignId);
  if (!campaign || !recipient) return { error: 'Campaign or recipient not found', status: 404 };
  if (!recipient.authorized) return { error: 'Recipient is not marked as authorized for this simulation', status: 403 };
  if (!token || token !== recipient.token) return { error: 'Invalid or missing simulation token', status: 403 };
  return { campaign, recipient };
}

function renderMail(req, campaign, recipient) {
  const links = buildRecipientLinks(req, campaign, recipient);
  const body = replaceTemplate(campaign.template.body, campaign, recipient, links, true);
  const subject = replaceTemplate(campaign.template.subject, campaign, recipient, links, false);
  const sender = escapeHtml(campaign.template.sender);
  const preheader = escapeHtml(campaign.template.preheader || 'Security awareness simulation');

  return `<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>${escapeHtml(subject)}</title>
  <link rel="stylesheet" href="/styles.css">
</head>
<body class="mail-shell">
  <main class="mail-card">
    <div class="simulation-ribbon">Local simulation preview - no external email was sent</div>
    <p class="eyebrow">From: ${sender}</p>
    <h1>${escapeHtml(subject)}</h1>
    <p class="muted">${preheader}</p>
    <section class="mail-body">${body}</section>
    <div class="mail-actions">
      <a class="primary-button" href="${escapeHtml(links.clickUrl)}">Open training page</a>
      <a class="secondary-button" href="${escapeHtml(links.reportUrl)}">Report as suspicious</a>
    </div>
    <img alt="" height="1" width="1" src="${escapeHtml(links.openUrl)}">
  </main>
</body>
</html>`;
}

function renderTrainingPage(req, campaign, recipient, mode) {
  const links = buildRecipientLinks(req, campaign, recipient);
  const reported = mode === 'reported';
  const title = reported ? 'Report received' : campaign.landing.headline;
  const intro = reported
    ? 'You used the reporting path. That is the preferred response for a suspicious message.'
    : campaign.landing.guidance;

  return `<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>${escapeHtml(title)}</title>
  <link rel="stylesheet" href="/styles.css">
</head>
<body class="training-shell">
  <main class="training-card">
    <p class="eyebrow">${escapeHtml(campaign.name)}</p>
    <h1>${escapeHtml(title)}</h1>
    <p>${escapeHtml(intro)}</p>
    <div class="cue-grid">
      <article>
        <strong>Verify context</strong>
        <span>Unexpected urgency, unusual sender behavior, or a vague request should trigger a pause.</span>
      </article>
      <article>
        <strong>Inspect links</strong>
        <span>Hover or long-press links before opening. Confirm the destination belongs to your organization.</span>
      </article>
      <article>
        <strong>Do not submit secrets</strong>
        <span>This simulator never collects credentials, payment details, MFA codes, or sensitive personal data.</span>
      </article>
      <article>
        <strong>Report quickly</strong>
        <span>Use your approved reporting channel so security teams can respond and protect others.</span>
      </article>
    </div>
    <a class="primary-button" href="${escapeHtml(links.completeUrl)}">Mark training complete</a>
  </main>
</body>
</html>`;
}

function renderCompletePage(campaign) {
  return `<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Training complete</title>
  <link rel="stylesheet" href="/styles.css">
</head>
<body class="training-shell">
  <main class="training-card compact">
    <p class="eyebrow">${escapeHtml(campaign.name)}</p>
    <h1>Training complete</h1>
    <p>Your simulation event was recorded locally for awareness reporting.</p>
    <a class="secondary-button" href="/">Return to dashboard</a>
  </main>
</body>
</html>`;
}

function makeCsvValue(value) {
  return `"${String(value ?? '').replaceAll('"', '""')}"`;
}

function buildCampaignCsv(req, db, campaignId) {
  const campaign = db.campaigns.find((item) => item.id === campaignId);
  if (!campaign) return null;

  const rows = [
    ['name', 'email', 'department', 'subject', 'mail_url', 'click_url', 'report_url']
  ];

  for (const recipient of db.recipients.filter((item) => item.campaignId === campaignId)) {
    const links = buildRecipientLinks(req, campaign, recipient);
    rows.push([
      recipient.name,
      recipient.email,
      recipient.department,
      replaceTemplate(campaign.template.subject, campaign, recipient, links, false),
      links.mailUrl,
      links.clickUrl,
      links.reportUrl
    ]);
  }

  return rows.map((row) => row.map(makeCsvValue).join(',')).join('\n');
}

async function serveStatic(res, pathname) {
  const rel = pathname === '/' ? 'index.html' : decodeURIComponent(pathname.slice(1));
  const filePath = path.join(PUBLIC_DIR, rel);
  const relative = path.relative(PUBLIC_DIR, filePath);

  if (relative.startsWith('..') || path.isAbsolute(relative)) {
    sendError(res, 403, 'Forbidden');
    return true;
  }

  try {
    const body = await fs.readFile(filePath);
    const type = STATIC_TYPES[path.extname(filePath).toLowerCase()] || 'application/octet-stream';
    send(res, 200, body, type);
    return true;
  } catch (error) {
    if (error.code === 'ENOENT') return false;
    throw error;
  }
}

async function handleApi(req, res, url) {
  const db = await readDb();
  const parts = url.pathname.split('/').filter(Boolean);

  if (req.method === 'GET' && url.pathname === '/api/summary') {
    sendJson(res, 200, summarizeDb(db));
    return;
  }

  if (req.method === 'GET' && url.pathname === '/api/campaigns') {
    sendJson(res, 200, db.campaigns.map((campaign) => ({ ...campaign, stats: campaignStats(db, campaign.id) })));
    return;
  }

  if (req.method === 'POST' && url.pathname === '/api/campaigns') {
    const body = await parseJsonBody(req);
    const template = body.template || {};
    const landing = body.landing || {};
    const campaign = {
      id: createId('camp'),
      name: normalizeText(body.name, 'Untitled Simulation'),
      objective: normalizeText(body.objective, 'Security awareness exercise'),
      status: 'active',
      createdAt: new Date().toISOString(),
      template: {
        sender: normalizeText(template.sender, 'Security Awareness Team <security-awareness@example.test>'),
        subject: normalizeText(template.subject, 'Security awareness exercise'),
        preheader: normalizeText(template.preheader, 'A sanctioned training exercise is available.'),
        body: normalizeText(
          template.body,
          'Hello {{name}},\n\nThis is an authorized awareness simulation for {{department}}.\n\nOpen the training page: {{trackingLink}}\n\nReport this simulation safely: {{reportLink}}'
        )
      },
      landing: {
        headline: normalizeText(landing.headline, 'This was a phishing simulation.'),
        guidance: normalizeText(
          landing.guidance,
          'No credentials were requested or collected. Review the cues below, then mark the training complete.'
        )
      }
    };

    const unsafeReason = validateSimulationContent({
      name: campaign.name,
      objective: campaign.objective,
      subject: campaign.template.subject,
      body: campaign.template.body,
      landing: `${campaign.landing.headline}\n${campaign.landing.guidance}`
    });
    if (unsafeReason) {
      sendError(res, 400, unsafeReason);
      return;
    }

    db.campaigns.push(campaign);
    await writeDb(db);
    sendJson(res, 201, campaign);
    return;
  }

  if (req.method === 'GET' && url.pathname === '/api/recipients') {
    const campaignId = url.searchParams.get('campaignId');
    const recipients = campaignId
      ? db.recipients.filter((recipient) => recipient.campaignId === campaignId)
      : db.recipients;
    sendJson(res, 200, recipients);
    return;
  }

  if (req.method === 'POST' && url.pathname === '/api/recipients') {
    const body = await parseJsonBody(req);
    const campaign = db.campaigns.find((item) => item.id === body.campaignId);
    if (!campaign) {
      sendError(res, 404, 'Campaign not found');
      return;
    }
    if (body.authorized !== true) {
      sendError(res, 400, 'You must confirm the recipients are in an authorized training scope.');
      return;
    }
    if (!Array.isArray(body.recipients) || body.recipients.length === 0) {
      sendError(res, 400, 'Provide at least one recipient.');
      return;
    }

    const created = [];
    for (const candidate of body.recipients.slice(0, 500)) {
      const result = requireSafeRecipient(candidate);
      if (result.error) {
        sendError(res, 400, result.error);
        return;
      }
      const duplicate = db.recipients.find(
        (recipient) => recipient.campaignId === campaign.id && recipient.email === result.value.email
      );
      if (duplicate) continue;
      created.push({ ...result.value, campaignId: campaign.id });
    }

    db.recipients.push(...created);
    await writeDb(db);
    sendJson(res, 201, created);
    return;
  }

  if (req.method === 'GET' && parts[0] === 'api' && parts[1] === 'events') {
    const campaignId = url.searchParams.get('campaignId');
    const events = campaignId ? db.events.filter((event) => event.campaignId === campaignId) : db.events;
    sendJson(res, 200, events.slice(-200).reverse());
    return;
  }

  if (req.method === 'POST' && url.pathname === '/api/events') {
    const body = await parseJsonBody(req);
    const event = await logEvent(req, db, body.campaignId, body.recipientId, body.type, body.metadata || {});
    sendJson(res, 201, event);
    return;
  }

  if (req.method === 'GET' && parts[0] === 'api' && parts[1] === 'export' && parts[2]) {
    const csv = buildCampaignCsv(req, db, parts[2]);
    if (!csv) {
      sendError(res, 404, 'Campaign not found');
      return;
    }
    send(res, 200, csv, 'text/csv; charset=utf-8', {
      'content-disposition': `attachment; filename="${parts[2]}-mail-merge.csv"`
    });
    return;
  }

  sendError(res, 404, 'API route not found');
}

async function handleSimulationRoute(req, res, url) {
  const db = await readDb();
  const parts = url.pathname.split('/').filter(Boolean);
  const token = url.searchParams.get('token');

  if (parts[0] === 'mail' && parts.length === 3) {
    const target = findAuthorizedTarget(db, parts[1], parts[2], token);
    if (target.error) {
      sendError(res, target.status, target.error);
      return true;
    }
    send(res, 200, renderMail(req, target.campaign, target.recipient), 'text/html; charset=utf-8');
    return true;
  }

  if (parts[0] === 'track' && parts[1] === 'open' && parts.length === 4) {
    const recipientId = parts[3].replace(/\.gif$/i, '');
    const target = findAuthorizedTarget(db, parts[2], recipientId, token);
    if (!target.error) {
      await logEvent(req, db, target.campaign.id, target.recipient.id, 'open', { source: 'tracking-pixel' });
    }
    send(res, 200, transparentGif, 'image/gif', {
      'cache-control': 'no-store, max-age=0'
    });
    return true;
  }

  if (parts[0] === 'landing' && parts.length === 3) {
    const target = findAuthorizedTarget(db, parts[1], parts[2], token);
    if (target.error) {
      sendError(res, target.status, target.error);
      return true;
    }
    await logEvent(req, db, target.campaign.id, target.recipient.id, 'click', { source: 'landing' });
    send(res, 200, renderTrainingPage(req, target.campaign, target.recipient, 'clicked'), 'text/html; charset=utf-8');
    return true;
  }

  if (parts[0] === 'report' && parts.length === 3) {
    const target = findAuthorizedTarget(db, parts[1], parts[2], token);
    if (target.error) {
      sendError(res, target.status, target.error);
      return true;
    }
    await logEvent(req, db, target.campaign.id, target.recipient.id, 'reported', { source: 'report-link' });
    send(res, 200, renderTrainingPage(req, target.campaign, target.recipient, 'reported'), 'text/html; charset=utf-8');
    return true;
  }

  if (parts[0] === 'complete' && parts.length === 3) {
    const target = findAuthorizedTarget(db, parts[1], parts[2], token);
    if (target.error) {
      sendError(res, target.status, target.error);
      return true;
    }
    await logEvent(req, db, target.campaign.id, target.recipient.id, 'trained', { source: 'training-page' });
    send(res, 200, renderCompletePage(target.campaign), 'text/html; charset=utf-8');
    return true;
  }

  return false;
}

async function requestHandler(req, res) {
  try {
    const url = new URL(req.url, `http://${req.headers.host || 'localhost'}`);

    if (url.pathname.startsWith('/api/')) {
      await handleApi(req, res, url);
      return;
    }

    if (await handleSimulationRoute(req, res, url)) {
      return;
    }

    if (req.method === 'GET' && (await serveStatic(res, url.pathname))) {
      return;
    }

    sendError(res, 404, 'Route not found');
  } catch (error) {
    const status = error.status || 500;
    sendError(res, status, status === 500 ? 'Internal server error' : error.message);
    if (status === 500) {
      console.error(error);
    }
  }
}

function createServer() {
  return http.createServer(requestHandler);
}

if (require.main === module) {
  ensureDb()
    .then(() => {
      createServer().listen(PORT, () => {
        console.log(`Phishing simulation tool running at http://127.0.0.1:${PORT}`);
        console.log('Use only for authorized security awareness training. No credentials are collected.');
      });
    })
    .catch((error) => {
      console.error(error);
      process.exit(1);
    });
}

module.exports = {
  createServer,
  readDb,
  writeDb,
  campaignStats,
  validateSimulationContent
};
