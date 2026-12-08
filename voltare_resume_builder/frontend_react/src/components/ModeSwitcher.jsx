import React from 'react';

export default function ModeSwitcher({ onSelectMode }) {
  return (
    <div className="mode-switcher-container" role="region" aria-label="Resume Mode Selection">
      <div className="mode-switcher-label">
        <span className="mode-icon" aria-hidden="true">⚡</span>
        <span>Choose a Resume Format</span>
      </div>

      <div className="mode-cards-grid">
        {/* MODE 1: Standard Voltare Resume Format */}
        <button
          type="button"
          className="mode-card"
          onClick={() => onSelectMode('standard')}
        >
          <div className="mode-card-header">
            <span className="mode-title">📄 Strict Format</span>
            <span className="mode-badge badge-standard">Strict Reference</span>
          </div>
          <div className="mode-card-content">
            <div className="mode-card-copy">
              <p className="mode-desc">
                Follow the official Voltare reference with a fixed section order, precise spacing, and carefully calibrated A4 layout.
              </p>
              <p className="mode-card-audience">
                <strong>Ideal for:</strong> applicants who need to match the official resume format exactly.
              </p>
            </div>
            <div className="mode-card-highlights">
              <span className="mode-highlights-label">Format highlights</span>
              <div className="mode-features-row">
                <span className="mode-pill">🔒 Official structure</span>
                <span className="mode-pill">📐 Fixed template</span>
                <span className="mode-pill">🎯 Calibrated A4 layout</span>
              </div>
            </div>
          </div>
        </button>

        {/* MODE 2: Voltare Technical Resume */}
        <button
          type="button"
          className="mode-card"
          onClick={() => onSelectMode('flexible')}
        >
          <div className="mode-card-header">
            <span className="mode-title">⚡ Technical Format</span>
            <span className="mode-badge badge-flexible">Tech & Software</span>
          </div>
          <div className="mode-card-content">
            <div className="mode-card-copy">
              <p className="mode-desc">
                Put your technical strengths up front with space for technology stacks, practical projects, GitHub links, and hands-on experience.
              </p>
              <p className="mode-card-audience">
                <strong>Ideal for:</strong> software developers, engineers, DevOps, data professionals, and technical graduates.
              </p>
            </div>
            <div className="mode-card-highlights">
              <span className="mode-highlights-label">Format highlights</span>
              <div className="mode-features-row">
                <span className="mode-pill">💻 Software & data</span>
                <span className="mode-pill">🐙 Projects & GitHub</span>
                <span className="mode-pill">📊 A4 layout balancing</span>
              </div>
            </div>
          </div>
        </button>

        {/* MODE 3: Voltare Non-Technical & Business Resume */}
        <button
          type="button"
          className="mode-card"
          onClick={() => onSelectMode('non_technical')}
        >
          <div className="mode-card-header">
            <span className="mode-title">💼 Non-Technical Format</span>
            <span className="mode-badge" style={{ background: '#e0f2fe', color: '#0369a1', borderColor: '#bae6fd' }}>Business & Ops</span>
          </div>
          <div className="mode-card-content">
            <div className="mode-card-copy">
              <p className="mode-desc">
                Emphasize achievements, leadership, communication, and measurable outcomes in a polished, easy-to-scan resume.
              </p>
              <p className="mode-card-audience">
                <strong>Ideal for:</strong> business, finance, marketing, consulting, HR, operations, and recent graduates.
              </p>
            </div>
            <div className="mode-card-highlights">
              <span className="mode-highlights-label">Format highlights</span>
              <div className="mode-features-row">
                <span className="mode-pill">📈 Business & operations</span>
                <span className="mode-pill">🎯 Strategy & impact</span>
                <span className="mode-pill">📄 Single-page A4</span>
              </div>
            </div>
          </div>
        </button>

        <article className="mode-card mode-card-upload" aria-label="Upload the Resume, coming soon">
          <div className="mode-card-header">
            <span className="mode-title">📤 Upload the Resume</span>
            <span className="mode-badge badge-upload">Coming Soon</span>
          </div>
          <div className="mode-card-content">
            <div className="mode-card-copy">
              <p className="mode-desc">
                Resume import is planned. When available, this option will help you start with the information in an existing resume.
              </p>
              <p className="mode-card-audience">
                <strong>Status:</strong> preview only; this option is not active yet.
              </p>
            </div>
            <div className="mode-card-highlights">
              <span className="mode-highlights-label">Planned experience</span>
              <div className="mode-features-row">
                <span className="mode-pill">📄 Start from an existing resume</span>
                <span className="mode-pill">✨ Coming soon</span>
              </div>
            </div>
          </div>
        </article>
      </div>
    </div>
  );
}
