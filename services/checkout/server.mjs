import { createServer } from 'node:http';
import { readFile } from 'node:fs/promises';
import {span, traceHeaders, finish} from './trace.mjs';

const defaults = { payment: 'http://payment:8080', notification: 'http://notification:8080', ledger: 'http://ledger:8080', fraud: 'http://fraud:8080' };
export function staticRoute(path) {
  if (path === '/') return ['index.html', 'text/html; charset=utf-8', 'no-cache'];
  if (/^\/assets\/[A-Za-z0-9_-]+\.(js|css)$/.test(path)) return [path.slice(1), path.endsWith('.js') ? 'text/javascript; charset=utf-8' : 'text/css; charset=utf-8', 'public, max-age=31536000, immutable'];
  return null;
}

export function handler(upstreams = defaults) {
  const checkoutCounts = new Map([['success',0],['invalid',0],['conflict',0],['dependency_error',0]]);
  const upstreamCounts = new Map();
  let checkoutSeconds = 0;
  const observeUpstream = (service, outcome) => { const key = `${service}:${outcome}`; upstreamCounts.set(key, (upstreamCounts.get(key) ?? 0) + 1); };
  async function call(service, path, body, trace) {
    const child = span(`upstream ${service}`,3,trace);
    try {
      const response = await fetch(upstreams[service]+path, {method:body?'POST':'GET',headers:{'content-type':'application/json',...traceHeaders(child)},body:body?JSON.stringify(body):undefined,signal:AbortSignal.timeout(5000)});
      if (!response.ok) { const error = new Error('upstream rejected request'); error.status = response.status; throw error; }
      const result = await response.json(); observeUpstream(service,'ok'); finish(child,true); return result;
    } catch(error) { observeUpstream(service,error.status?'rejected':'unavailable'); finish(child,false); throw error; }
  }
  return async (req,res) => {
    const checkoutRequest = req.method==='POST' && req.url==='/api/checkout';
    const trace = checkoutRequest ? span('checkout request',2) : null;
    const started = performance.now();
    const send=(status,body)=>{if(checkoutRequest){const outcome=status===200?'success':status===409?'conflict':status===502?'dependency_error':'invalid'; checkoutCounts.set(outcome,checkoutCounts.get(outcome)+1); checkoutSeconds+=(performance.now()-started)/1000;}finish(trace,status<400);res.writeHead(status,{'content-type':'application/json','cache-control':'no-store',...(trace?{'x-lab-trace-id':trace.traceId}:{})});res.end(JSON.stringify(body));};
    if(req.method==='GET' && req.url==='/metrics') {
      const lines=['# TYPE fintech_checkout_requests_total counter', ...[...checkoutCounts].map(([outcome,count])=>`fintech_checkout_requests_total{outcome="${outcome}"} ${count}`),'# TYPE fintech_checkout_duration_seconds_sum counter',`fintech_checkout_duration_seconds_sum ${checkoutSeconds}`,'# TYPE fintech_upstream_requests_total counter', ...[...upstreamCounts].map(([key,count])=>{const [service,outcome]=key.split(':');return `fintech_upstream_requests_total{service="${service}",outcome="${outcome}"} ${count}`;})];
      res.writeHead(200,{'content-type':'text/plain; version=0.0.4; charset=utf-8','cache-control':'no-store'});return res.end(lines.join('\n')+'\n');
    }
    if(req.method==='GET' && req.url==='/healthz') return send(200,{status:'ok'});
    const route = ['GET','HEAD'].includes(req.method) ? staticRoute(req.url) : null;
    if(route) {
      const [file,type,cache]=route;
      try {const content=await readFile(new URL('dist/'+file,import.meta.url));res.writeHead(200,{'content-type':type,'content-length':content.length,'cache-control':cache,'content-security-policy':"default-src 'self'; object-src 'none'; base-uri 'none'",'x-content-type-options':'nosniff'});return res.end(req.method === 'HEAD' ? undefined : content);}
      catch {return send(404,{error:'asset unavailable'});}
    }
    if(req.method!=='POST'||req.url!=='/api/checkout') return send(404,{error:'not found'});
    let input;
    try {
      let size=0; const chunks=[]; for await(const chunk of req){size+=chunk.length;if(size>4096)return send(413,{error:'body too large'});chunks.push(chunk);}
      input=JSON.parse(Buffer.concat(chunks).toString('utf8'));
    } catch {return send(400,{error:'invalid JSON'});}
    if(typeof input?.orderId!=='string'||!/^demo-[a-zA-Z0-9-]{1,48}$/.test(input.orderId)||!Number.isSafeInteger(input.amountCents)||input.amountCents<1||input.amountCents>100000||!Array.isArray(input.features)||input.features.length!==3||!input.features.every(v=>typeof v==='number'&&Number.isFinite(v)&&v>=0&&v<=1))return send(400,{error:'invalid synthetic checkout'});
    try {
      const [fraud,ledger]=await Promise.all([call('fraud','/predict',{features:input.features},trace),call('ledger','/api/ledger',undefined,trace)]);
      const payment=await call('payment','/payments',{orderId:input.orderId,amountCents:input.amountCents},trace);
      const notification=await call('notification','/notifications',{orderId:input.orderId,event:payment.status},trace);
      return send(200,{synthetic:true,payment,notification,fraud,ledger});
    } catch(error){return send(error.status===409?409:502,{error:'synthetic checkout dependency failed; retry using the same order ID'});}
  };
}

if(process.env.NODE_ENV!=='test')createServer(handler()).listen(8080,'0.0.0.0');
