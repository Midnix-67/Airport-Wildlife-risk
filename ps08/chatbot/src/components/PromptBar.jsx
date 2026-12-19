import { isValidElement, useCallback, useEffect, useId, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { animate, useMotionValue, useMotionValueEvent, useReducedMotion } from 'motion/react';
import { HugeiconsIcon } from '@hugeicons/react';
import { ArrowDown01Icon, PlusSignIcon, Tick02Icon } from '@hugeicons/core-free-icons';
import './PromptBar.css';

const ARROW_UP = [12, 4, 19, 11, 12.35, 4.35, 12.35, 20, 11.65, 20, 11.65, 4.35, 5, 11];
const SQUARE = [12, 6, 18, 6, 18, 12, 18, 18, 6, 18, 6, 12, 6, 6];
const EASE_IN_OUT = [0.77, 0, 0.175, 1];
const LINE = 22;

const mix = (a, b, t) => a + (b - a) * t;
const pathAt = (a, b, t) => {
  let d = '';
  for (let i = 0; i < a.length; i += 2) {
    d += `${i ? 'L' : 'M'}${mix(a[i], b[i], t).toFixed(2)} ${mix(a[i + 1], b[i + 1], t).toFixed(2)}`;
  }
  return `${d}Z`;
};

const parseToken = draft => {
  const m = draft.match(/(^|\s)([@/])([\w-]*)$/);
  if (!m) return null;
  return { kind: m[2] === '@' ? 'at' : 'slash', query: m[3].toLowerCase(), start: m.index + m[1].length };
};

const renderIcon = (icon, size) =>
  isValidElement(icon) ? icon : <HugeiconsIcon icon={icon} size={size} strokeWidth={1.8} />;

function SendGlyph({ busy, morphDuration = 240, squash = 0.12, tilt = 8 }) {
  const reduce = useReducedMotion();
  const svgRef = useRef(null);
  const pathRef = useRef(null);
  const dir = useRef(busy ? 1 : -1);
  const t = useMotionValue(busy ? 1 : 0);

  useEffect(() => {
    const target = busy ? 1 : 0;
    dir.current = busy ? 1 : -1;
    if (t.get() === target) return undefined;
    const controls = animate(t, target, reduce ? { duration: 0 } : { duration: morphDuration / 1000, ease: EASE_IN_OUT });
    return () => controls.stop();
  }, [busy, morphDuration, reduce, t]);

  useMotionValueEvent(t, 'change', v => {
    pathRef.current?.setAttribute('d', pathAt(ARROW_UP, SQUARE, v));
    const goo = reduce ? 0 : Math.sin(v * Math.PI);
    const sx = 1 - squash * goo;
    if (svgRef.current) {
      svgRef.current.style.transform = goo ? `rotate(${dir.current * tilt * goo}deg) scale(${sx}, ${1 / sx})` : '';
    }
  });

  return (
    <svg ref={svgRef} className="prompt-bar__glyph" viewBox="0 0 24 24" aria-hidden="true" fill="currentColor" stroke="currentColor" strokeWidth="2" strokeLinejoin="round">
      <path ref={pathRef} d={pathAt(ARROW_UP, SQUARE, t.get())} />
    </svg>
  );
}

export default function PromptBar({
  placeholder = 'Ask anything',
  sources = [],
  commands = [],
  models = [],
  defaultModel = '',
  efforts = ['Low', 'Medium', 'High', 'Extra', 'Max'],
  defaultEffort = '',
  onEffortChange,
  busy = false,
  onSend,
  onStop,
  background = '#19191b',
  color = '#fafafa',
  menuBackground = '#19191b',
  sparkColor = '#905bff',
  width = 448,
  radius = 22,
  maxRows = 5,
  morphDuration = 240,
  squash = 0.12,
  tilt = 8,
  pressScale = 0.96,
  className = ''
}) {
  const rootRef = useRef(null);
  const inputRef = useRef(null);
  const glowRef = useRef(null);
  const rowRefs = useRef([]);
  const [draft, setDraft] = useState('');
  const [modelKey, setModelKey] = useState(defaultModel);
  const [plusOpen, setPlusOpen] = useState(false);
  const [modelOpen, setModelOpen] = useState(false);
  const [effortOpen, setEffortOpen] = useState(false);
  const [dismissed, setDismissed] = useState(false);
  const [active, setActive] = useState(0);
  const [pressed, setPressed] = useState(false);
  const [effortIndex, setEffortIndex] = useState(() => {
    const i = efforts.indexOf(defaultEffort);
    return i >= 0 ? i : Math.max(0, Math.floor((efforts.length - 1) / 2));
  });

  const model = models.find(m => m.key === modelKey) ?? models[0];
  const menuId = useId();
  const token = dismissed || modelOpen || effortOpen ? null : parseToken(draft);
  const open = plusOpen ? 'at' : (token?.kind ?? (modelOpen ? 'model' : effortOpen && efforts.length ? 'effort' : null));
  const query = plusOpen ? '' : (token?.query ?? '');
  const list = useMemo(() => {
    if (open === 'at') return sources.filter(s => s.name.toLowerCase().includes(query));
    if (open === 'slash') return commands.filter(c => c.name.replace(/^\//, '').toLowerCase().startsWith(query));
    if (open === 'model') return models;
    return [];
  }, [open, query, sources, commands, models]);

  const cursor = Math.min(active, Math.max(0, list.length - 1));
  const armed = busy || draft.trim().length > 0;
  const level = efforts[effortIndex] ?? '';
  const fraction = effortIndex / Math.max(1, efforts.length - 1);
  const maxed = efforts.length > 1 && effortIndex === efforts.length - 1;

  const focusInput = () => inputRef.current?.focus({ preventScroll: true });
  const closeMenus = useCallback(() => {
    setPlusOpen(false);
    setModelOpen(false);
    setEffortOpen(false);
  }, []);

  useLayoutEffect(() => {
    const glow = glowRef.current;
    const row = rowRefs.current[cursor];
    if (!glow || !row || !open || open === 'effort') return;
    glow.style.top = `${row.offsetTop}px`;
    glow.style.height = `${row.offsetHeight}px`;
    glow.style.opacity = '1';
  }, [open, cursor, list]);

  useLayoutEffect(() => {
    const el = inputRef.current;
    if (!el) return;
    el.style.height = '0px';
    const max = LINE * maxRows;
    el.style.height = `${Math.min(el.scrollHeight, max)}px`;
    el.style.overflowY = el.scrollHeight > max ? 'auto' : 'hidden';
  }, [draft, maxRows]);

  useEffect(() => {
    if (!open) return undefined;
    const onDown = e => {
      if (!rootRef.current?.contains(e.target)) {
        closeMenus();
        setDismissed(true);
      }
    };
    document.addEventListener('pointerdown', onDown);
    return () => document.removeEventListener('pointerdown', onDown);
  }, [open, closeMenus]);

  const pick = row => {
    if (open === 'model') {
      setModelKey(row.key);
      setModelOpen(false);
      focusInput();
      return;
    }
    const head = token ? draft.slice(0, token.start) : draft;
    setDraft(open === 'at' ? `${head}@${row.name} ` : `${head}${row.name} `);
    setPlusOpen(false);
    setDismissed(false);
    focusInput();
  };

  const send = () => {
    if (!draft.trim() || busy) return;
    onSend?.(draft.trim(), { attachments: [], model, effort: level });
    setDraft('');
    setDismissed(false);
    closeMenus();
    focusInput();
  };

  const setEffort = i => {
    const next = Math.max(0, Math.min(efforts.length - 1, i));
    setEffortIndex(next);
    onEffortChange?.(efforts[next]);
  };

  const onKeyDown = e => {
    if (open && list.length) {
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault();
        setActive((cursor + (e.key === 'ArrowDown' ? 1 : list.length - 1)) % list.length);
        return;
      }
      if ((e.key === 'Enter' || e.key === 'Tab') && !e.shiftKey) {
        e.preventDefault();
        pick(list[cursor]);
        return;
      }
    }
    if (e.key === 'Escape' && open) {
      e.preventDefault();
      setDismissed(true);
      closeMenus();
      return;
    }
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      send();
    }
  };

  return (
    <div
      ref={rootRef}
      className={`prompt-bar${className ? ` ${className}` : ''}`}
      data-busy={busy ? '' : undefined}
      style={{
        '--pb-bg': background,
        '--pb-ink': color,
        '--pb-menu': menuBackground,
        '--pb-w': `${width}px`,
        '--pb-radius': `${radius}px`,
        '--pb-spark': sparkColor,
        '--pb-accent': maxed ? 'color-mix(in srgb, var(--pb-spark) 62%, var(--pb-ink))' : color,
        '--pb-fade': '340ms cubic-bezier(0.32, 0, 0.18, 1)',
        '--pb-fill': 'linear-gradient(110deg, color-mix(in srgb, var(--pb-spark) 72%, #221153), var(--pb-spark) 40%, color-mix(in srgb, var(--pb-spark) 75%, white) 60%, var(--pb-spark))',
        '--pb-press': pressScale
      }}
    >
      {open ? (
        <div
          className="prompt-bar__menu"
          id={menuId}
          role={open === 'effort' ? 'dialog' : list.length ? 'listbox' : 'status'}
          aria-label={open === 'at' ? 'Sources' : open === 'slash' ? 'Commands' : open === 'model' ? 'Models' : 'Effort'}
          data-kind={open}
        >
          {open === 'effort' ? (
            <>
              <div className="prompt-bar__level"><span>{level}</span></div>
              <div
                className="prompt-bar__effort-track"
                role="slider"
                tabIndex={0}
                aria-label="Reasoning effort"
                aria-valuemin={0}
                aria-valuemax={efforts.length - 1}
                aria-valuenow={effortIndex}
                aria-valuetext={level}
                style={{ '--pb-position': `${fraction}` }}
                onPointerDown={e => {
                  const rect = e.currentTarget.getBoundingClientRect();
                  const k = Math.min(1, Math.max(0, (e.clientX - rect.left - 14) / Math.max(1, rect.width - 28)));
                  setEffort(Math.round(k * (efforts.length - 1)));
                }}
                onKeyDown={e => {
                  if (e.key === 'ArrowRight' || e.key === 'ArrowUp') { e.preventDefault(); setEffort(effortIndex + 1); }
                  else if (e.key === 'ArrowLeft' || e.key === 'ArrowDown') { e.preventDefault(); setEffort(effortIndex - 1); }
                  else if (e.key === 'Escape' || e.key === 'Enter') { e.preventDefault(); closeMenus(); focusInput(); }
                }}
              >
                <span className="prompt-bar__rail">
                  <span className="prompt-bar__fill"><span className="prompt-bar__tint" data-max={maxed ? '' : undefined} /></span>
                  {efforts.map((label, i) => (
                    <span key={label} className="prompt-bar__tick" data-on={i <= effortIndex ? '' : undefined} style={{ left: `${(100 * i) / Math.max(1, efforts.length - 1)}%` }} />
                  ))}
                  <span className="prompt-bar__thumb" />
                </span>
              </div>
            </>
          ) : (
            <>
              <span ref={glowRef} className="prompt-bar__glow" aria-hidden="true" />
              {list.map((row, i) => (
                <button
                  key={row.key}
                  ref={el => { rowRefs.current[i] = el; }}
                  type="button"
                  role="option"
                  tabIndex={-1}
                  id={`${menuId}-${i}`}
                  aria-selected={i === cursor}
                  className="prompt-bar__row"
                  onMouseDown={e => e.preventDefault()}
                  onPointerMove={() => setActive(i)}
                  onClick={() => pick(row)}
                >
                  {open === 'at' ? <span className="prompt-bar__row-icon">{renderIcon(row.icon, 15)}</span> : null}
                  <span className="prompt-bar__row-name">{row.name}</span>
                  {row.description ? <span className="prompt-bar__row-desc">{row.description}</span> : null}
                  {open === 'model' ? (
                    <>
                      <span className="prompt-bar__row-tag">{row.tag}</span>
                      <span className="prompt-bar__row-check" data-on={row.key === model?.key ? '' : undefined}>
                        <HugeiconsIcon icon={Tick02Icon} size={13} strokeWidth={2.5} />
                      </span>
                    </>
                  ) : null}
                </button>
              ))}
              {list.length === 0 ? <div className="prompt-bar__empty">No matches</div> : null}
            </>
          )}
        </div>
      ) : null}

      <div className="prompt-bar__field" role="presentation" onClick={e => { if (!e.target.closest('button')) focusInput(); }}>
        <textarea
          ref={inputRef}
          className="prompt-bar__input"
          rows={1}
          value={draft}
          placeholder={placeholder}
          aria-label="Prompt"
          aria-autocomplete="list"
          aria-controls={open ? menuId : undefined}
          onChange={e => {
            setDraft(e.target.value);
            setDismissed(false);
            closeMenus();
            setActive(0);
          }}
          onKeyDown={onKeyDown}
        />
        <div className="prompt-bar__bar">
          <button
            type="button"
            className="prompt-bar__tool"
            aria-label="Add sources"
            aria-haspopup="listbox"
            aria-expanded={plusOpen}
            data-on={plusOpen ? '' : undefined}
            onMouseDown={e => e.preventDefault()}
            onClick={() => { setDismissed(true); setModelOpen(false); setEffortOpen(false); setActive(0); setPlusOpen(v => !v); focusInput(); }}
          >
            <HugeiconsIcon icon={PlusSignIcon} size={20} strokeWidth={2} />
          </button>
          {models.length > 0 ? (
            <button
              type="button"
              className="prompt-bar__pick"
              aria-label="Choose model"
              aria-haspopup="listbox"
              aria-expanded={modelOpen}
              data-on={modelOpen ? '' : undefined}
              onMouseDown={e => e.preventDefault()}
              onClick={() => { setDismissed(true); setPlusOpen(false); setEffortOpen(false); setActive(Math.max(0, models.indexOf(model))); setModelOpen(v => !v); focusInput(); }}
            >
              <span>{model.name}</span>
              <HugeiconsIcon icon={ArrowDown01Icon} size={14} strokeWidth={2} />
            </button>
          ) : null}
          {efforts.length > 0 ? (
            <button
              type="button"
              className="prompt-bar__pick"
              aria-label="Choose effort"
              data-max={maxed ? '' : undefined}
              aria-haspopup="dialog"
              aria-expanded={effortOpen}
              data-on={effortOpen ? '' : undefined}
              onClick={() => { setDismissed(true); setPlusOpen(false); setModelOpen(false); setEffortOpen(v => !v); }}
            >
              <span>{level}</span>
            </button>
          ) : null}
          <span className="prompt-bar__spacer" />
          <button
            type="button"
            className="prompt-bar__send"
            disabled={!armed}
            aria-label={busy ? 'Stop' : 'Send'}
            data-armed={armed ? '' : undefined}
            data-pressed={pressed ? '' : undefined}
            onMouseDown={e => e.preventDefault()}
            onPointerDown={() => armed && setPressed(true)}
            onPointerUp={() => setPressed(false)}
            onPointerCancel={() => setPressed(false)}
            onPointerLeave={() => setPressed(false)}
            onClick={() => (busy ? onStop?.() : send())}
          >
            <SendGlyph busy={busy} morphDuration={morphDuration} squash={squash} tilt={tilt} />
          </button>
        </div>
      </div>
    </div>
  );
}
