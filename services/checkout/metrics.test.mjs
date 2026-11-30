import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createServer} from 'node:http';
process.env.NODE_ENV='test';
const {handler}=await import('./server.mjs');

test('checkout metrics count fixed invalid outcome without raw request identifiers', async()=>{
  const server=createServer(handler());
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  const base=`http://127.0.0.1:${server.address().port}`;
  try {
    const response=await fetch(base+'/api/checkout',{method:'POST',body:JSON.stringify({orderId:'private-placeholder',amountCents:1,features:[0,0,0]})});
    assert.equal(response.status,400);
    const metrics=await (await fetch(base+'/metrics')).text();
    assert.match(metrics,/fintech_checkout_requests_total\{outcome="invalid"\} 1/);
    assert.match(metrics,/fintech_checkout_requests_total\{outcome="success"\} 0/);
    assert.doesNotMatch(metrics,/private-placeholder/);
  } finally { await new Promise(resolve=>server.close(resolve)); }
});
