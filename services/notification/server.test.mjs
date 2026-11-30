import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createServer } from 'node:http';
process.env.NODE_ENV='test';
const { handler } = await import('./server.mjs');
const { parentContext } = await import('./trace.mjs');

test('trace context accepts only sampled, nonzero W3C identifiers', () => {
  const t='1234567890abcdef1234567890abcdef', p='1234567890abcdef';
  assert.deepEqual(parentContext(`00-${t}-${p}-01`), {traceId:t,parentSpanId:p});
  for (const value of [undefined, `00-${'0'.repeat(32)}-${p}-01`, `00-${t}-${'0'.repeat(16)}-01`, `00-${t}-${p}-00`, 'invalid']) assert.equal(parentContext(value),null);
});

test('idempotent synthetic notification and invalid input', async () => {
  const server=createServer(handler()); await new Promise(r=>server.listen(0,'127.0.0.1',r));
  try {
    const url=`http://127.0.0.1:${server.address().port}/notifications`;
    const call=body=>fetch(url,{method:'POST',body:JSON.stringify(body)});
    assert.equal((await call({orderId:'demo-one',event:'MOCK_APPROVED'})).status,201);
    assert.equal((await call({orderId:'demo-one',event:'MOCK_APPROVED'})).status,200);
    assert.equal((await call({orderId:'real-one',event:'MOCK_APPROVED'})).status,400);
  } finally { await new Promise(r=>server.close(r)); }
});
