import React, { useEffect, useId, useRef, useState } from 'react';
import './VoltareLoader.css';

const LETTERS = ['O', 'L', 'T', 'A', 'R', 'E'];
const LETTER_REVEAL_OFFSETS_MS = [220, 470, 710, 950, 1190, 1430];

export default function VoltareLoader({ onComplete }) {
  const uid = useId().replace(/:/g, '');
  const gradChampagneId = `vlWaveChampagne-${uid}`;
  const gradBurgundyId = `vlWaveBurgundy-${uid}`;
  const gradIvorySilkId = `vlWaveIvorySilk-${uid}`;

  const loaderRef = useRef(null);
  const stageRef = useRef(null);
  const emblemRef = useRef(null);
  const [reducedMotion] = useState(
    () =>
      typeof window !== 'undefined' &&
      typeof window.matchMedia === 'function' &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches
  );
  const [ringDissolved, setRingDissolved] = useState(reducedMotion);
  const [emblemState, setEmblemState] = useState(reducedMotion ? 'anchored' : 'initial'); // initial | loading | expanded | anchored
  const [waveActive, setWaveActive] = useState(false);
  const [waveDissipating, setWaveDissipating] = useState(false);
  const [visibleLetters, setVisibleLetters] = useState(() => Array(LETTERS.length).fill(reducedMotion));
  const [taglineVisible, setTaglineVisible] = useState(reducedMotion);
  const [fadingOut, setFadingOut] = useState(false);

  const onCompleteRef = useRef(onComplete);
  useEffect(() => {
    onCompleteRef.current = onComplete;
  }, [onComplete]);

  useEffect(() => {
    const prevOverflow = document.documentElement.style.overflow;
    document.documentElement.style.overflow = 'hidden';

    const timers = [];
    let rafId = null;
    let isMounted = true;

    const schedule = (fn, delayMs) => {
      const id = window.setTimeout(() => {
        if (isMounted) fn();
      }, delayMs);
      timers.push(id);
    };

    const computeExactCenterOffset = () => {
      try {
        const loaderEl = loaderRef.current;
        const stageEl = stageRef.current;
        const emblemEl = emblemRef.current;
        if (!loaderEl || !stageEl || !emblemEl) return;

        const prevTransition = emblemEl.style.transition;
        const prevTransform = emblemEl.style.transform;

        emblemEl.style.transition = 'none';
        emblemEl.style.transform = 'translate(0px, 0px) scale(1)';

        const stageRect = stageEl.getBoundingClientRect();
        const emblemRect = emblemEl.getBoundingClientRect();

        const stageCenterX = stageRect.left + stageRect.width / 2;
        const stageCenterY = stageRect.top + stageRect.height / 2;
        const emblemCenterX = emblemRect.left + emblemRect.width / 2;
        const emblemCenterY = emblemRect.top + emblemRect.height / 2;

        const dx = Math.round((stageCenterX - emblemCenterX) * 100) / 100;
        const dy = Math.round((stageCenterY - emblemCenterY) * 100) / 100;

        loaderEl.style.setProperty('--vl-center-dx', `${dx}px`);
        loaderEl.style.setProperty('--vl-center-dy', `${dy}px`);

        emblemEl.style.transform = prevTransform;
        void emblemEl.offsetWidth;
        emblemEl.style.transition = prevTransition;
      } catch {
        // Safe fallback: leave offsets at 0px if DOM measurement fails
      }
    };

    const finishLoader = () => {
      document.documentElement.style.overflow = prevOverflow;
      if (typeof onCompleteRef.current === 'function') {
        onCompleteRef.current();
      }
    };

    if (reducedMotion) {
      schedule(() => setFadingOut(true), 650);
      schedule(finishLoader, 1100);

      return () => {
        isMounted = false;
        timers.forEach((id) => window.clearTimeout(id));
        document.documentElement.style.overflow = prevOverflow;
      };
    }

    computeExactCenterOffset();

    const handleResize = () => computeExactCenterOffset();
    window.addEventListener('resize', handleResize);
    window.addEventListener('orientationchange', handleResize);

    if (document.fonts && document.fonts.ready) {
      document.fonts.ready
        .then(() => {
          if (isMounted) computeExactCenterOffset();
        })
        .catch(() => {});
    }

    // Stage 1 (0.00s - 1.80s): Circular progress ring draws around centered V-wings
    rafId = window.requestAnimationFrame(() => {
      if (isMounted) setEmblemState('loading');
    });

    // Stage 2 (2.05s - 2.95s): Ring dissolves outward & V-wings expand
    schedule(() => {
      setRingDissolved(true);
      setEmblemState('expanded');
    }, 2050);

    // Stage 3 (2.95s): V-wings glide left to anchor the wordmark
    schedule(() => {
      setEmblemState('anchored');
    }, 2950);

    // Stage 4 (3.55s - 5.15s): Silk wave ribbon sweeps & reveals O-L-T-A-R-E
    schedule(() => {
      setWaveActive(true);
    }, 3550);

    LETTERS.forEach((_, idx) => {
      schedule(() => {
        setVisibleLetters((prev) => {
          if (prev[idx]) return prev;
          const next = [...prev];
          next[idx] = true;
          return next;
        });
      }, 3550 + LETTER_REVEAL_OFFSETS_MS[idx]);
    });

    schedule(() => {
      setWaveDissipating(true);
    }, 5150);

    // Stage 5 (5.30s - 6.80s): "Talent, Elevated" reveals, then smooth fade-out
    schedule(() => {
      setTaglineVisible(true);
    }, 5300);

    schedule(() => {
      setFadingOut(true);
    }, 6350);

    schedule(finishLoader, 6800);

    return () => {
      isMounted = false;
      if (rafId !== null) window.cancelAnimationFrame(rafId);
      timers.forEach((id) => window.clearTimeout(id));
      window.removeEventListener('resize', handleResize);
      window.removeEventListener('orientationchange', handleResize);
      document.documentElement.style.overflow = prevOverflow;
    };
  }, [reducedMotion]);

  const emblemClass = [
    'vl-emblem-box',
    emblemState === 'loading' ? 'state-loading' : '',
    emblemState === 'expanded' ? 'state-expanded' : '',
    emblemState === 'anchored' ? 'state-anchored' : '',
  ]
    .filter(Boolean)
    .join(' ');

  const waveClass = [
    'vl-wave-overlay',
    waveActive ? 'is-active' : '',
    waveDissipating ? 'is-dissipating' : '',
  ]
    .filter(Boolean)
    .join(' ');

  return (
    <div
      ref={loaderRef}
      id="voltare-loader"
      className={[
        fadingOut ? 'is-fading-out' : '',
        reducedMotion ? 'is-reduced-motion' : '',
      ]
        .filter(Boolean)
        .join(' ')}
      role="status"
      aria-label="Loading VOLTARE Resume Builder"
    >
      <div className="vl-stage" ref={stageRef}>
        {!reducedMotion && (
          <div className={`vl-ring-wrap${ringDissolved ? ' is-dissolved' : ''}`}>
            <svg className="vl-ring-svg" viewBox="0 0 200 200" aria-hidden="true">
              <circle className="vl-ring-track" cx="100" cy="100" r="84" />
              <circle className="vl-ring-progress" cx="100" cy="100" r="84" />
            </svg>
          </div>
        )}

        <div className="vl-lockup">
          <div className={emblemClass} ref={emblemRef}>
            <svg
              className="vl-emblem-svg"
              viewBox="0 0 240 240"
              fill="none"
              xmlns="http://www.w3.org/2000/svg"
              aria-hidden="true"
            >
              <path
                d="M18 16 C40 60 76 102 106 136 C120 152 126 168 121 179 C136 167 144 148 139 128 C166 102 198 62 222 16 C224 48 224 78 221 94 C205 112 188 124 172 134 C190 128 205 121 216 112 C205 144 188 166 140 178 C151 178 160 177 168 176 C152 196 136 213 120 226 C104 213 88 196 72 176 C80 177 89 178 100 178 C52 166 35 144 24 112 C35 121 50 128 68 134 C52 124 35 112 19 94 C16 78 16 48 18 16 Z"
                fill="#7D1128"
              />
            </svg>
          </div>

          <div className="vl-text-block">
            {!reducedMotion && (
              <div className={waveClass} aria-hidden="true">
                <svg
                  className="vl-wave-svg"
                  viewBox="0 0 420 120"
                  preserveAspectRatio="none"
                >
                  <defs>
                    <linearGradient id={gradChampagneId} x1="0%" y1="50%" x2="100%" y2="50%">
                      <stop offset="0%" stopColor="#D8B88A" stopOpacity="0" />
                      <stop offset="28%" stopColor="#D8B88A" stopOpacity="0.72" />
                      <stop offset="62%" stopColor="#7D1128" stopOpacity="0.34" />
                      <stop offset="88%" stopColor="#D8B88A" stopOpacity="0.78" />
                      <stop offset="100%" stopColor="#F7F3EF" stopOpacity="0" />
                    </linearGradient>
                    <linearGradient id={gradBurgundyId} x1="0%" y1="50%" x2="100%" y2="50%">
                      <stop offset="0%" stopColor="#7D1128" stopOpacity="0" />
                      <stop offset="35%" stopColor="#7D1128" stopOpacity="0.48" />
                      <stop offset="72%" stopColor="#D8B88A" stopOpacity="0.65" />
                      <stop offset="100%" stopColor="#7D1128" stopOpacity="0" />
                    </linearGradient>
                    <linearGradient id={gradIvorySilkId} x1="0%" y1="50%" x2="100%" y2="50%">
                      <stop offset="0%" stopColor="#F7F3EF" stopOpacity="0" />
                      <stop offset="45%" stopColor="#FFFFFF" stopOpacity="0.92" />
                      <stop offset="82%" stopColor="#D8B88A" stopOpacity="0.55" />
                      <stop offset="100%" stopColor="#F7F3EF" stopOpacity="0" />
                    </linearGradient>
                  </defs>

                  <path
                    className="vl-wave-strand vl-wave-strand-1"
                    d="M -10 88 C 52 114, 114 34, 186 58 C 258 82, 316 26, 428 48"
                    stroke={`url(#${gradChampagneId})`}
                    strokeWidth="3.2"
                  />
                  <path
                    className="vl-wave-strand vl-wave-strand-2"
                    d="M -6 96 C 64 118, 128 42, 198 66 C 268 90, 324 34, 430 56"
                    stroke={`url(#${gradBurgundyId})`}
                    strokeWidth="1.8"
                  />
                  <path
                    className="vl-wave-strand vl-wave-strand-3"
                    d="M -12 80 C 48 104, 108 26, 178 50 C 248 74, 308 18, 424 40"
                    stroke={`url(#${gradIvorySilkId})`}
                    strokeWidth="2.4"
                  />
                  <path
                    className="vl-wave-strand vl-wave-strand-4"
                    d="M 4 102 C 74 122, 138 50, 208 72 C 278 94, 336 42, 432 62"
                    stroke={`url(#${gradChampagneId})`}
                    strokeWidth="1.3"
                  />

                  <circle className="vl-wave-sparkle" style={{ '--sp-delay': '0.14s' }} cx="44" cy="84" r="2.2" fill="#D8B88A" />
                  <circle className="vl-wave-sparkle" style={{ '--sp-delay': '0.28s' }} cx="106" cy="54" r="1.8" fill="#7D1128" />
                  <circle className="vl-wave-sparkle" style={{ '--sp-delay': '0.42s' }} cx="168" cy="58" r="2.5" fill="#D8B88A" />
                  <circle className="vl-wave-sparkle" style={{ '--sp-delay': '0.56s' }} cx="236" cy="68" r="1.9" fill="#7D1128" />
                  <circle className="vl-wave-sparkle" style={{ '--sp-delay': '0.70s' }} cx="304" cy="46" r="2.4" fill="#D8B88A" />
                  <circle className="vl-wave-sparkle" style={{ '--sp-delay': '0.84s' }} cx="372" cy="48" r="2.0" fill="#D8B88A" />
                </svg>
              </div>
            )}

            <div className="vl-wordmark" aria-label="OLTARE">
              {LETTERS.map((char, idx) => (
                <span
                  key={char}
                  className={`vl-letter${visibleLetters[idx] ? ' is-visible' : ''}`}
                  data-letter={char}
                >
                  {char}
                </span>
              ))}
            </div>
            <div className={`vl-tagline${taglineVisible ? ' is-visible' : ''}`}>
              Talent, Elevated
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
