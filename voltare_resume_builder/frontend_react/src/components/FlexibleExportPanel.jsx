import React from 'react';

export default function FlexibleExportPanel({
  validation,
  sectionStatus = {},
  onNavigateTab,
  onDownloadPdf,
  isGeneratingPdf = false,
  isOverflowing = false,
}) {
  const { progressPercent, canDownloadPdf } = validation;

  const sections = [
    { id: 'personal', name: 'Personal Details', complete: Boolean(sectionStatus.personal), required: true },
    { id: 'summary', name: 'Professional Summary', complete: Boolean(sectionStatus.summary), required: true },
    { id: 'education', name: 'Education (3 Required)', complete: Boolean(sectionStatus.education), required: true },
    { id: 'projects', name: 'Projects (1 Required)', complete: Boolean(sectionStatus.projects), required: true },
    { id: 'skills', name: 'Skills Matrix', complete: Boolean(sectionStatus.skills), required: false },
    { id: 'experience', name: 'Work Experience', complete: Boolean(sectionStatus.experience), required: false },
    { id: 'certifications', name: 'Certifications', complete: Boolean(sectionStatus.certifications), required: false },
    { id: 'custom', name: 'Custom Section', complete: Boolean(sectionStatus.custom), required: false },
  ];

  const requiredSections = sections.filter(s => s.required);
  const completedRequired = requiredSections.filter(s => s.complete).length;
  const allRequiredDone = completedRequired === requiredSections.length;
  const isDownloadEnabled = (allRequiredDone || canDownloadPdf) && !isOverflowing;

  return (
    <div className="validation-export-section">
      {isOverflowing && (
        <div className="preview-overflow-banner" style={{ marginBottom: '12px' }}>
          ⚠️ <strong>Page Overflow:</strong> Your content exceeds 1 A4 page even at maximum compression. Shorten a few bullet points so nothing is cut off in the PDF.
        </div>
      )}

      {/* Glassmorphic PDF Download Button */}
      <button
        type="button"
        className="voltare-btn vb-download-glass-btn"
        disabled={!isDownloadEnabled || isGeneratingPdf}
        onClick={onDownloadPdf}
        title={isDownloadEnabled ? "Export strictly single-page vector A4 PDF" : "Complete required sections above to unlock download"}
      >
        {isGeneratingPdf ? (
          <>
            <span className="spinner" />
            <span>Generating Strict Single-Page PDF...</span>
          </>
        ) : (
          <>
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
              <polyline points="7 10 12 15 17 10" />
              <line x1="12" y1="15" x2="12" y2="3" />
            </svg>
            <span>Download Single-Page PDF</span>
          </>
        )}
      </button>

      {!isDownloadEnabled && !isOverflowing && (
        <div className="vb-download-hint">
          Complete required sections (Personal, Summary, 3 Education, 1 Project) to unlock PDF download.
        </div>
      )}
    </div>
  );
}
