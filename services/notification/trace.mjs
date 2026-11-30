import { randomBytes } from 'node:crypto';

const nanos = () => String(BigInt(Date.now()) * 1000000n);

export function parentContext(value) {
  if (typeof value !== 'string') return null;
  const match = /^00-([0-9a-f]{32})-([0-9a-f]{16})-01$/.exec(value);
  if (!match || /^0+$/.test(match[1]) || /^0+$/.test(match[2])) return null;
  return {traceId: match[1], parentSpanId: match[2]};
}

export function startNotificationTrace(header) {
  if (process.env.TRACE_LAB_ENABLED !== '1') return null;
  const parent = parentContext(header);
  return parent && {...parent, spanId: randomBytes(8).toString('hex'), name: 'notification transaction', kind: 2, startTimeUnixNano: nanos()};
}

export function finishNotificationTrace(span, status) {
  if (!span) return;
  const body = {resourceSpans:[{resource:{attributes:[{key:'service.name',value:{stringValue:'notification'}}]},scopeSpans:[{scope:{name:'portfolio-lab'},spans:[{...span,endTimeUnixNano:nanos(),status:{code:status<400?1:2}}]}]}]};
  void fetch('http://jaeger:4318/v1/traces',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(body),signal:AbortSignal.timeout(2000)}).catch(()=>{});
}
