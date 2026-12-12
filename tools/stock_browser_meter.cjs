// A browser can make a landing request before the data request. Charge each allowed send separately.
const {readSync, writeSync} = require('node:fs');

function beforeSend() {
  if (!process.argv.includes('--meter')) return;
  writeSync(2, 'SEND\n');
  const byte = Buffer.alloc(1);
  if (readSync(0, byte, 0, 1) !== 1 || byte[0] !== 49) throw Error('request cancelled');
}

function httpFailure(status, retryAfter) {
  const delay = (retryAfter || '').trim();
  return Error('HTTP ' + status + (/^[0-9A-Za-z :,\-]{1,50}$/.test(delay) ? ' RETRY ' + delay : ''));
}

function fail(error) {
  const message = error.message || '';
  if (message === "Playwright unavailable" || message === "Chrome unavailable") console.error(message);
  else if (/^HTTP \d{3}( RETRY [0-9A-Za-z :,\-]{1,50})?$/.test(message)) console.error(message);
  else if (/timeout|timed out|net::ERR_(EMPTY_RESPONSE|CONNECTION_(RESET|CLOSED|REFUSED)|NETWORK_CHANGED)|failed to fetch/i.test(message)) console.error('TEMPORARY');
  else console.error('browser document unavailable');
  process.exitCode = 1;
}

module.exports = {beforeSend, httpFailure, fail};
