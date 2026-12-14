import React from 'react';

const FORMAT_LABELS = {
  standard: 'Standard Format',
  flexible: 'Technical Format',
  non_technical: 'Non-Technical Format',
};

export default function BuilderHeader({ resumeMode, onBack }) {
  const formatLabel = FORMAT_LABELS[resumeMode] || 'Standard Format';

  return (
    <header className="vb-workspace-header vb-glass-surface" role="banner">
      <div className="vb-header-left">
        <div className="vb-header-brand">
          <img
            src="/voltare_logo.png"
            alt="Voltare — Talent, Elevated"
            className="vb-header-logo"
          />
          <div className="vb-header-titles">
            <span className="vb-header-title">VOLTARE</span>
            <span className="vb-header-subtitle">Official Resume Builder</span>
          </div>
        </div>
      </div>

      <div className="vb-header-right">
        <span className="vb-format-badge" aria-label={`Current format: ${formatLabel}`}>
          {formatLabel}
        </span>
        <button
          type="button"
          className="vb-back-btn"
          onClick={onBack}
        >
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M19 12H5" />
            <path d="M12 19l-7-7 7-7" />
          </svg>
          <span>Back to Formats</span>
        </button>
      </div>
    </header>
  );
}
