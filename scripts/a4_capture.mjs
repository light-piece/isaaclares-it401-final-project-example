// Run local Chrome with --remote-debugging-port=9237, then node this file.
// Uses Node's built-in CDP/WebSocket support; no browser package is required.
import { writeFile } from 'node:fs/promises';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const tabs = await (await fetch('http://127.0.0.1:9237/json')).json();
const ws = new WebSocket(tabs.find(tab => tab.type === 'page').webSocketDebuggerUrl);
await new Promise(resolve => ws.addEventListener('open', resolve, { once: true }));
let identifier = 0;
let loaded;
const pending = new Map();
const errors = [];
ws.addEventListener('message', event => {
  const message = JSON.parse(event.data);
  if (message.method === 'Page.loadEventFired') loaded?.();
  if (message.method === 'Runtime.exceptionThrown') errors.push(message.params.exceptionDetails.text);
  if (pending.has(message.id)) {
    const { resolve, reject } = pending.get(message.id);
    pending.delete(message.id);
    message.error ? reject(new Error(JSON.stringify(message.error))) : resolve(message.result);
  }
});
const send = (method, params = {}) => new Promise((resolve, reject) => {
  const id = ++identifier; pending.set(id, { resolve, reject });
  ws.send(JSON.stringify({ id, method, params }));
});
const evaluate = async expression => {
  const result = await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
  if (result.exceptionDetails) throw new Error(JSON.stringify(result.exceptionDetails));
  return result.result.value;
};
const navigate = async url => {
  let timer;
  const ready = new Promise((resolve, reject) => {
    loaded = resolve;
    timer = setTimeout(() => reject(new Error(`Timed out loading ${url}`)), 45000);
  });
  try {
    await send('Page.navigate', { url: url.startsWith('file:') ? url : `http://127.0.0.1:5067${url}` });
    await ready;
    await evaluate('document.fonts.ready.then(() => true)');
  } finally { clearTimeout(timer); loaded = undefined; }
};
await send('Page.enable');
await send('Runtime.enable');
await send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 1100, deviceScaleFactor: 1, mobile: false });
if (process.argv.includes('--pdf')) {
  await navigate(pathToFileURL(resolve('docs/submission/a4-submission.html')).href);
  await evaluate('Promise.all([...document.images].map(image => image.decode())).then(() => true)');
  await send('Emulation.setEmulatedMedia', { media: 'print' });
  const pdf = await send('Page.printToPDF', { printBackground: true, preferCSSPageSize: true,
    displayHeaderFooter: true, headerTemplate: '<span></span>',
    footerTemplate: '<div style="font-size:8px;width:100%;text-align:center;color:#536274">Isaac Lares · IT 401 · A4 · <span class="pageNumber"></span> / <span class="totalPages"></span></div>',
    marginTop: .5, marginBottom: .55, marginLeft: .55, marginRight: .55 });
  await writeFile('docs/submission/InfraRisk-Analyzer-A4.pdf', Buffer.from(pdf.data, 'base64'));
  console.log('PDF written: docs/submission/InfraRisk-Analyzer-A4.pdf');
  ws.close();
  process.exit(0);
}
const checks = [];
const capture = async (name, selector = 'body', height = 1100) => {
  const clip = await evaluate(`(()=>{const top=Math.max(0,document.querySelector(${JSON.stringify(selector)}).getBoundingClientRect().top+scrollY-24);return {x:0,y:top,width:innerWidth,height:Math.min(${height},document.documentElement.scrollHeight-top),scale:1}})()`);
  const result = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: true, clip });
  await writeFile(`docs/screenshots/${name}.png`, Buffer.from(result.data, 'base64'));
};
for (const [name, path, selector, height] of [
  ['a4-final-search-form', '/investigations/search', 'body', 1100],
  ['a4-final-results', '/investigations/search?q=network', '.search-results-heading', 1050],
  ['a4-final-filtered', '/investigations/search?q=network&source=AWS&source_type=Incident+Evidence&incident_type=Network&technology=storage&sort=relevance', '.search-form', 1050],
  ['a4-final-ranked', '/investigations/search?q=rollback&sort=relevance', '.search-results-heading', 1100],
  ['a4-final-sorted', '/investigations/search?q=DNS&sort=title', '.search-results-heading', 1100],
  ['a4-final-pagination', '/investigations/search?q=DNS&sort=title&page=2', '.search-results-heading', 800],
  ['a4-final-no-results', '/investigations/search?q=quantum+storage', '.search-results-heading', 650],
  ['a4-final-invalid', '/investigations/search?q=network&page=abc', '.search-form', 1050],
  ['a4-final-telemetry', '/a4-demo/telemetry', 'body', 1100],
]) {
  await navigate(path);
  checks.push(await evaluate(`({capture:${JSON.stringify(name)},width:innerWidth,overflow:document.documentElement.scrollWidth>innerWidth,results:document.querySelector('.search-results-heading h2')?.textContent.trim(),previous:!!document.querySelector('[rel="prev"]'),next:!!document.querySelector('[rel="next"]')})`));
  await capture(name, selector, height);
  console.log(`Captured ${name}`);
}
await send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 1, mobile: true });
await navigate('/investigations/search?q=network');
checks.push(await evaluate(`({capture:'mobile-results',width:innerWidth,overflow:document.documentElement.scrollWidth>innerWidth})`));
await capture('a4-final-mobile', '.search-results-heading', 1300);
await evaluate(`document.querySelector('[data-card-focus]').click()`);
checks.push(await evaluate(`({focused:document.querySelectorAll('.is-focus').length,muted:document.querySelectorAll('.is-muted').length})`));
await send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'reduce' }] });
await navigate('/investigations/search?q=network');
checks.push(await evaluate(`({reducedMotion:matchMedia('(prefers-reduced-motion: reduce)').matches,animation:getComputedStyle(document.querySelector('.semantic-highways span'),'::after').animationName})`));
if (checks.some(check => check.overflow) || errors.length) throw new Error(JSON.stringify({ checks, errors }));
await writeFile('docs/a4/browser-verification.json', JSON.stringify({ checks, javascriptErrors: errors }, null, 2) + '\n');
console.log('Browser checks passed at 1440px and 390px.');
ws.close();
