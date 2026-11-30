import { randomBytes } from 'node:crypto';

const enabled = process.env.TRACE_LAB_ENABLED === '1';
const nanos = () => String(BigInt(Date.now()) * 1000000n);
const random = bytes => randomBytes(bytes).toString('hex');

export function span(name, kind, parent) {
  if (!enabled) return null;
  return {traceId: parent?.traceId ?? random(16), spanId: random(8), ...(parent ? {parentSpanId: parent.spanId} : {}), name, kind, startTimeUnixNano: nanos()};
}

export function traceHeaders(value) {
  return value ? {traceparent: `00-${value.traceId}-${value.spanId}-01`} : {};
}

export function finish(value, ok) {
  if (!value) return;
  const record = {...value, endTimeUnixNano: nanos(), status: {code: ok ? 1 : 2}};
  // Only fixed lab service/span names are exported; no order payload, IDs or features.
  const body = {resourceSpans: [{resource: {attributes: [{key:'service.name',value:{stringValue:'checkout'}}]}, scopeSpans:[{scope:{name:'portfolio-lab'},spans:[record]}]}]};
  void fetch('http://jaeger:4318/v1/traces', {method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(body),signal:AbortSignal.timeout(2000)}).catch(()=>{});
}
