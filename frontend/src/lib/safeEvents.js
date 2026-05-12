import { api } from './api.js';

const BLOCKED_KEYS = [
  'password',
  'passcode',
  'credential',
  'mfa',
  'otp',
  'totp',
  'token',
  'cookie',
  'session',
  'authorization',
  'secret'
];

function scrubMetadata(metadata = {}) {
  return Object.fromEntries(
    Object.entries(metadata)
      .filter(([key]) => !BLOCKED_KEYS.some((blocked) => key.toLowerCase().includes(blocked)))
      .map(([key, value]) => [key, typeof value === 'string' ? value.slice(0, 180) : value])
  );
}

export function clearDecoySecrets(scope = document) {
  scope.querySelectorAll('[data-decoy-secret], input[type="password"]').forEach((element) => {
    element.value = '';
    element.removeAttribute('name');
  });
}

export async function recordSafeEvent(token, eventType, elementId = '', metadata = {}) {
  return api('/events/target', {
    method: 'POST',
    body: JSON.stringify({
      token,
      event_type: eventType,
      element_id: elementId,
      metadata: scrubMetadata(metadata)
    })
  });
}
