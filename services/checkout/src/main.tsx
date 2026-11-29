import React, { useState } from 'react';
import { createRoot } from 'react-dom/client';
import '../style.css';

type ServiceResult = { synthetic: true; payment: { status: string }; notification: { status: string }; fraud: { score: number }; ledger: { balanceCents: number } };

function App() {
  const [orderId, setOrderId] = useState('demo-001');
  const [amount, setAmount] = useState('12500');
  const [status, setStatus] = useState('Ready for a local demo.');
  const [result, setResult] = useState<ServiceResult | { error: string } | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true); setResult(null); setStatus('Running local services…');
    try {
      const response = await fetch('/api/checkout', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ orderId, amountCents: Number(amount), features: [0.4, 0.5, 0.3] }) });
      const value = await response.json();
      setResult(value);
      setStatus(response.ok ? 'Synthetic checkout complete.' : 'Request was rejected.');
    } catch { setStatus('Local service unavailable.'); }
    finally { setBusy(false); }
  }

  return <main>
    <header><p className="eyebrow">Independent engineering portfolio</p><h1>FinTech checkout lab</h1><p>Exercise four local microservices using synthetic data only. No money moves and no messages are sent.</p></header>
    <section><h2>Run a mock checkout</h2><form onSubmit={submit}>
      <label>Demo order ID <input required pattern="demo-[a-zA-Z0-9-]{1,48}" value={orderId} onChange={e => setOrderId(e.target.value)} /></label>
      <label>Amount (integer cents) <input type="number" required min="1" max="100000" value={amount} onChange={e => setAmount(e.target.value)} /></label>
      <button disabled={busy}>Submit synthetic checkout</button>
    </form></section>
    <section aria-live="polite"><h2>Service responses</h2><p id="status">{status}</p><pre id="result">{result ? JSON.stringify(result, null, 2) : ''}</pre></section>
  </main>;
}

createRoot(document.getElementById('root')!).render(<App />);
