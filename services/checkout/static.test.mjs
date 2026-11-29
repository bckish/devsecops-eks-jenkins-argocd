import { test } from 'node:test';
import assert from 'node:assert/strict';
process.env.NODE_ENV = 'test';
const { staticRoute } = await import('./server.mjs');

test('HTML is revalidated while versioned assets are cacheable', () => {
  assert.equal(staticRoute('/')[2], 'no-cache');
  assert.equal(staticRoute('/assets/index-Ab12.js')[2], 'public, max-age=31536000, immutable');
  assert.equal(staticRoute('/assets/index-Ab12.css')[1], 'text/css; charset=utf-8');
  assert.equal(staticRoute('/api/checkout'), null);
});
