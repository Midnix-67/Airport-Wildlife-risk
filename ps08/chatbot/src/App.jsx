import { useEffect, useRef, useState } from 'react';
import {
  Calendar03Icon,
  ChartLineData01Icon,
  File02Icon,
  Globe02Icon,
  Mail01Icon
} from '@hugeicons/core-free-icons';
import GradientASCII from './components/GradientASCII.jsx';
import PromptBar from './components/PromptBar.jsx';
import { answerFromKnowledge, loadStaticKnowledge } from './localResponder.js';
import './App.css';

const RAW_DASHBOARD_URL = import.meta.env.VITE_DASHBOARD_URL || 'http://localhost:8501';
const DASHBOARD_URL = /^https?:\/\//i.test(RAW_DASHBOARD_URL) ? RAW_DASHBOARD_URL : 'http://localhost:8501';

const SOURCES = [
  { key: 'dataset', name: 'Dataset Stats', description: '128k cleaned FAA records', icon: ChartLineData01Icon },
  { key: 'model', name: 'XGBoost Model', description: 'Metrics, tuning & predictions', icon: Globe02Icon },
  { key: 'priorities', name: 'Risk Priorities', description: 'Airport/month hotspots', icon: Calendar03Icon },
  { key: 'leakage', name: 'Leakage Audit', description: 'Pre-strike feature check', icon: File02Icon },
  { key: 'limits', name: 'Limitations', description: 'Bias & caveats', icon: Mail01Icon }
];

const COMMANDS = [
  { key: 'summary', name: '/summary', description: 'Dataset & model snapshot' },
  { key: 'metrics', name: '/metrics', description: 'Test-set model comparison' },
  { key: 'factors', name: '/factors', description: 'Top risk-driving features' },
  { key: 'priorities', name: '/priorities', description: 'Top monitoring hotspots' },
  { key: 'airports', name: '/airports', description: 'Top reported airports' },
  { key: 'predict', name: '/predict', description: 'Live XGBoost risk estimate' },
  { key: 'limits', name: '/limits', description: 'Voluntary reporting caveats' },
  { key: 'help', name: '/help', description: 'Show all commands' }
];

const MODELS = [
  { key: 'xgboost', name: 'XGBoost', tag: 'Main' },
  { key: 'analyst', name: 'EDA Analyst', tag: 'Data' },
  { key: 'all', name: 'All Models', tag: 'Compare' }
];

const EFFORTS = ['Low', 'Medium', 'High', 'Extra', 'Max'];

const STARTERS = [
  'Predict risk at KDEN in September during EN ROUTE with mammals',
  'Compare XGBoost vs all baseline models',
  'What are the top risk factors?',
  'Show top monitoring priorities'
];

// Safe inline markdown renderer (bold, code, italic) with zero dangerouslySetInnerHTML.
function renderInline(text, keyPrefix) {
  const parts = String(text).split(/(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)/g);
  return parts.map((part, i) => {
    const key = `${keyPrefix}-${i}`;
    if (part.startsWith('**') && part.endsWith('**')) return <strong key={key}>{part.slice(2, -2)}</strong>;
    if (part.startsWith('`') && part.endsWith('`')) return <code key={key}>{part.slice(1, -1)}</code>;
    if (part.startsWith('*') && part.endsWith('*')) return <em key={key}>{part.slice(1, -1)}</em>;
    return part;
  });
}

function MessageBody({ text }) {
  const lines = String(text).split('\n');
  const blocks = [];
  let bullets = [];
  const flushBullets = idx => {
    if (!bullets.length) return;
    blocks.push(
      <ul key={`ul-${idx}`}>
        {bullets.map((item, j) => (
          <li key={`li-${idx}-${j}`}>{renderInline(item, `li-${idx}-${j}`)}</li>
        ))}
      </ul>
    );
    bullets = [];
  };

  lines.forEach((raw, idx) => {
    const line = raw.trim();
    if (!line) {
      flushBullets(idx);
      return;
    }
    if (line.startsWith('- ')) {
      bullets.push(line.slice(2));
      return;
    }
    flushBullets(idx);
    if (line.startsWith('### ')) {
      blocks.push(<h3 key={`h3-${idx}`}>{renderInline(line.slice(4), `h3-${idx}`)}</h3>);
    } else {
      blocks.push(<p key={`p-${idx}`}>{renderInline(line, `p-${idx}`)}</p>);
    }
  });
  flushBullets(lines.length);
  return <div className="msg-body">{blocks}</div>;
}

export default function App() {
  const [messages, setMessages] = useState([]);
  const [busy, setBusy] = useState(false);
  const [summary, setSummary] = useState(null);
  const controllerRef = useRef(null);
  const endRef = useRef(null);

  useEffect(() => {
    fetch('/api/summary')
      .then(r => {
        const ct = r.headers.get('content-type') || '';
        return r.ok && ct.includes('application/json') ? r.json() : Promise.reject(new Error('no api'));
      })
      .then(data => {
        if (data?.total_records) setSummary(data);
      })
      .catch(() => {
        loadStaticKnowledge()
          .then(kb => setSummary(kb.summary))
          .catch(() => {});
      });
  }, []);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [messages, busy]);

  const sendMessage = async (text, opts = {}) => {
    const clean = text.trim();
    if (!clean || busy) return;
    const modelKey = opts.model?.key ?? 'xgboost';
    const effort = opts.effort ?? 'Medium';

    setMessages(prev => [...prev, { id: `${Date.now()}-u`, role: 'user', text: clean }]);
    setBusy(true);
    const controller = new AbortController();
    controllerRef.current = controller;

    try {
      const res = await fetch('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: clean, model: modelKey, effort }),
        signal: controller.signal
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const contentType = res.headers.get('content-type') || '';
      if (!contentType.includes('application/json')) throw new Error('Non-JSON response');
      const data = await res.json();
      setMessages(prev => [
        ...prev,
        {
          id: `${Date.now()}-a`,
          role: 'assistant',
          text: data.reply,
          sources: data.sources ?? [],
          tables: data.tables ?? []
        }
      ]);
    } catch (err) {
      if (err.name === 'AbortError') return;
      try {
        // Fallback to static snapshot when hosted on Vercel without Python backend.
        const kb = await loadStaticKnowledge();
        const data = answerFromKnowledge(kb, clean, effort);
        setMessages(prev => [
          ...prev,
          {
            id: `${Date.now()}-s`,
            role: 'assistant',
            text: data.reply,
            sources: data.sources ?? [],
            tables: data.tables ?? []
          }
        ]);
      } catch {
        setMessages(prev => [
          ...prev,
          {
            id: `${Date.now()}-e`,
            role: 'assistant',
            text: 'Could not reach the PS08 Chat API or static knowledge snapshot.',
            error: true,
            sources: [],
            tables: []
          }
        ]);
      }
    } finally {
      controllerRef.current = null;
      setBusy(false);
    }
  };

  const isEmpty = messages.length === 0;

  return (
    <div className={`app-shell${isEmpty ? ' app-shell--empty' : ''}`}>
      <div className="app-bg" aria-hidden="true">
        <GradientASCII
          colors={['#1e3fd8', '#f6f8ff', '#a5d8ff', '#38bdf8']}
          shape="horizon"
          characters=" =+xX0S8#@"
          cellSize={18}
          density={0.8}
        />
      </div>

      <header className="app-header">
        <div className="app-brand">
          <h1 className="app-title">PS08 Wildlife Risk AI</h1>
          {summary ? (
            <span className="app-pill">
              {summary.total_records.toLocaleString()} strikes · {summary.selected_model} PR-AUC {summary.pr_auc}
            </span>
          ) : null}
        </div>
        <div className="app-actions">
          <a className="app-btn" href={DASHBOARD_URL} target="_blank" rel="noopener noreferrer">
            Dashboard
          </a>
          <button
            type="button"
            className="app-btn"
            onClick={() => {
              controllerRef.current?.abort();
              setMessages([]);
            }}
          >
            New chat
          </button>
        </div>
      </header>

      <main className="chat-main">
        <div className="chat-container" role="log" aria-live="polite" aria-label="Conversation messages">
          {messages.length === 0 ? (
            <section className="welcome" aria-label="Quick start">
              <h2>Airport Wildlife Risk Intelligence</h2>
              <div className="starter-marquee" aria-label="Suggested prompts">
                <div className="starter-track">
                  <div className="starter-set">
                    {STARTERS.map(q => (
                      <button key={q} type="button" className="starter-chip" onClick={() => sendMessage(q)}>
                        {q}
                      </button>
                    ))}
                  </div>
                  <div className="starter-set starter-set--dup" aria-hidden="true">
                    {STARTERS.map(q => (
                      <button key={`dup-${q}`} type="button" className="starter-chip" tabIndex={-1} onClick={() => sendMessage(q)}>
                        {q}
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            </section>
          ) : (
            messages.map(msg => (
              <article key={msg.id} className={`msg msg--${msg.role}`}>
                <span className="msg-role">{msg.role === 'user' ? 'You' : 'PS08 Assistant'}</span>
                <div className={msg.error ? 'msg-error' : undefined}>
                  <MessageBody text={msg.text} />
                </div>
                {msg.tables?.map((tbl, idx) => (
                  <div key={`${msg.id}-t-${idx}`} className="table-wrap">
                    <table className="chat-table">
                      <caption className="visually-hidden">Query result table</caption>
                      <thead>
                        <tr>
                          {tbl.headers.map(h => (
                            <th key={h} scope="col">{h}</th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {tbl.rows.map((r, ri) => (
                          <tr key={ri}>
                            {r.map((cell, ci) => (
                              <td key={ci}>{cell}</td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ))}
                {msg.sources?.length ? (
                  <div className="sources-row" aria-label="Data sources">
                    {msg.sources.map(src => (
                      <span key={src} className="source-chip">{src}</span>
                    ))}
                  </div>
                ) : null}
              </article>
            ))
          )}
          {busy ? (
            <article className="msg msg--assistant">
              <span className="msg-role">PS08 Assistant</span>
              <p>Querying local PS08 model and datasets…</p>
            </article>
          ) : null}
          <div ref={endRef} />
        </div>
      </main>

      <div className="composer-dock">
        <PromptBar
          placeholder="Ask about strikes, metrics, airports, or /predict KDEN sep en route mammals"
          sources={SOURCES}
          commands={COMMANDS}
          models={MODELS}
          efforts={EFFORTS}
          busy={busy}
          onSend={sendMessage}
          onStop={() => controllerRef.current?.abort()}
          background="rgba(18, 22, 34, 0.9)"
          color="#f4f7ff"
          menuBackground="#141824"
          sparkColor="#38bdf8"
          width={720}
          radius={22}
          maxRows={5}
        />
      </div>
    </div>
  );
}
