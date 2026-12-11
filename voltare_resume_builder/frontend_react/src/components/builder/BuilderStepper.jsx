import React from 'react';

export default function BuilderStepper({ steps, activeId, onSelectStep }) {
  const activeIdx = Math.max(0, steps.findIndex((s) => s.id === activeId));
  const completedCount = steps.filter((s) => s.completed).length;
  const pct = Math.round((completedCount / Math.max(1, steps.length)) * 100);
  const progressPct = Math.round(((activeIdx + 1) / Math.max(1, steps.length)) * 100);

  return (
    <nav className="vb-stepper-card vb-glass-card" aria-label="Resume builder steps">
      <div className="vb-stepper-top">
        <span className="vb-stepper-step-label">
          Step {activeIdx + 1} of {steps.length} — {steps[activeIdx]?.shortLabel || steps[activeIdx]?.label}
        </span>
        <span className="vb-stepper-pct" aria-live="polite">
          {completedCount}/{steps.length} Completed ({pct}%)
        </span>
      </div>

      <div
        className="vb-stepper-bar"
        role="progressbar"
        aria-label="Step progress"
        aria-valuemin={1}
        aria-valuemax={steps.length}
        aria-valuenow={activeIdx + 1}
      >
        <span className="vb-stepper-bar-fill" style={{ width: `${progressPct}%` }} />
      </div>

      <div className="vb-stepper-list" role="tablist" aria-label="Resume sections">
        {steps.map((step, idx) => {
          const isActive = step.id === activeId;
          const isDone = Boolean(step.completed);
          return (
            <button
              key={step.id}
              type="button"
              role="tab"
              aria-selected={isActive}
              className={`vb-step-pill${isActive ? ' is-active' : ''}${isDone ? ' is-complete' : ''}`}
              onClick={() => onSelectStep(step.id)}
              title={`${idx + 1}. ${step.shortLabel || step.label}${isDone ? ' (Completed)' : ''}`}
            >
              <span className="vb-step-num" aria-hidden="true">
                {isDone && !isActive ? (
                  <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
                    <polyline points="20 6 9 17 4 12" />
                  </svg>
                ) : (
                  idx + 1
                )}
              </span>
              <span className="vb-step-name">{step.shortLabel || step.label}</span>
            </button>
          );
        })}
      </div>
    </nav>
  );
}
