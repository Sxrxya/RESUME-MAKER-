import React, { useState } from 'react';
import { toStructuredData, estimateLines } from '../constants/limits';
import { isValidEmail, isValidPhone, isValidLinkedIn } from '../utils/contactValidation';
import { trackPdfGenerated } from '../utils/trackVisit';

export default function ValidationExport({
  formData,
  sectionStatus,
  onNavigateTab,
  onDownloadHtml,
  layoutOverridesRef,
  isOverflowing = false,
}) {
  const [isGenerating, setIsGenerating] = useState(false);
  const [pdfReady, setPdfReady] = useState(false);
  const [pdfDownloadUrl, setPdfDownloadUrl] = useState('');
  const [generationError, setGenerationError] = useState(null);

  const sections = [
    { id: 'personal', name: 'Personal Information', complete: sectionStatus.personal, required: true },
    { id: 'summary', name: 'Professional Summary', complete: sectionStatus.summary, required: true },
    { id: 'education', name: 'Education', complete: sectionStatus.education, required: true },
    { id: 'research', name: 'Project 1 (Compulsory)', complete: sectionStatus.research, required: true },
    { id: 'experience', name: 'Experience', complete: sectionStatus.experience, required: true },
    { id: 'achievements', name: 'Achievements & Leadership', complete: sectionStatus.achievements, required: false },
  ];

  const requiredSections = sections.filter(s => s.required);
  const completedRequired = requiredSections.filter(s => s.complete).length;
  const allRequiredDone = completedRequired === requiredSections.length;
  const progressPercent = Math.round((completedRequired / requiredSections.length) * 100);

  const getPendingReasons = () => {
    const reasons = [];
    if (!sectionStatus.personal) {
      const missing = [];
      if (!formData.first_name?.trim()) missing.push('First Name');
      if (!formData.second_name?.trim()) missing.push('Last Name');
      if (!formData.city_country?.trim()) missing.push('City, Country');
      if (!formData.linkedin_url?.trim()) missing.push('LinkedIn URL');
      else if (!isValidLinkedIn(formData.linkedin_url)) missing.push('valid LinkedIn URL (linkedin.com/...)');
      if (!formData.phone?.trim()) missing.push('Phone Number');
      else if (!isValidPhone(formData.phone)) missing.push('valid Phone (7–15 digits)');
      if (!formData.email?.trim()) missing.push('Email');
      else if (!isValidEmail(formData.email)) missing.push('valid Email (name@domain.tld)');
      if (missing.length) reasons.push(`Personal: ${missing.join(', ')}`);
    }
    if (!sectionStatus.summary) {
      const issues = [];
      if (!formData.summary?.trim()) issues.push('Summary');
      else if (estimateLines(formData.summary) > 5) issues.push('Summary exceeds 5 lines');
      if (!formData.skills?.trim()) issues.push('Skills');
      else if (estimateLines(formData.skills) > 2) issues.push('Skills exceeds 2 lines');
      if (issues.length) reasons.push(`Summary: ${issues.join(', ')}`);
    }
    if (!sectionStatus.education) {
      const missingEntries = [1, 2, 3].filter(
        i => !formData[`edu_${i}_university`]?.trim() || !formData[`edu_${i}_city`]?.trim() || !formData[`edu_${i}_program`]?.trim() || !formData[`edu_${i}_start`]?.trim() || !formData[`edu_${i}_end`]?.trim()
      );
      if (missingEntries.length) reasons.push(`Education: complete Entry ${missingEntries.join(', ')} (University/School, City, Program, From, To)`);
    }
    if (!sectionStatus.research) {
      const missing = [];
      if (!formData.res_1_title?.trim()) missing.push('Title');
      if (!formData.res_1_org?.trim()) missing.push('Organization');
      if (!formData.res_1_start?.trim()) missing.push('Start Date');
      if (!formData.res_1_end?.trim()) missing.push('End Date');
      if (!formData.res_1_b1?.trim()) missing.push('Bullet 1');
      if (!formData.res_1_b2?.trim()) missing.push('Bullet 2');
      if (missing.length) reasons.push(`Project 1: ${missing.join(', ')}`);
    }
    if (!sectionStatus.experience) {
      const missing = [];
      if (!formData.exp_1_company?.trim()) missing.push('Company');
      if (!formData.exp_1_domain?.trim()) missing.push('Domain');
      if (!formData.exp_1_role?.trim()) missing.push('Role');
      if (!formData.exp_1_location?.trim()) missing.push('Location');
      if (!formData.exp_1_start?.trim()) missing.push('Start Date');
      if (!formData.exp_1_end?.trim()) missing.push('End Date');
      if (!formData.exp_1_b1?.trim()) missing.push('Bullet 1');
      if (!formData.exp_1_b2?.trim()) missing.push('Bullet 2');
      if (missing.length) reasons.push(`Experience 1: ${missing.join(', ')}`);
    }
    return reasons;
  };
  const pendingReasons = !allRequiredDone ? getPendingReasons() : [];

  const handleGeneratePdf = async () => {
    if (!allRequiredDone || isGenerating || isOverflowing) return;
    setIsGenerating(true);
    setGenerationError(null);
    setPdfReady(false);

    const structured = toStructuredData(formData);

    try {
      const response = await fetch('/api/generate-pdf', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          data: structured,
          layout_overrides: layoutOverridesRef?.current || null,
        }),
      });

      if (!response.ok) {
        const errorData = await response.json().catch(() => ({}));
        const msg = errorData.detail?.errors?.join(' ') || errorData.detail?.message || errorData.detail || 'PDF generation failed';
        throw new Error(msg);
      }

      const resData = await response.json();
      setPdfDownloadUrl(resData.download_url);
      trackPdfGenerated();

      // Strictly trigger direct .pdf file download (no Print / Save As dialog)
      const fileResp = await fetch(resData.download_url);
      if (!fileResp.ok) throw new Error('Failed to fetch generated PDF');
      const blob = await fileResp.blob();
      const blobUrl = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = blobUrl;
      a.download = resData.filename || 'Voltare_Resume.pdf';
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(blobUrl);

      setPdfReady(true);
    } catch (err) {
      console.error('PDF generation error:', err);
      setGenerationError(err.message || 'PDF export failed. Make sure the backend server is running.');
    } finally {
      setIsGenerating(false);
    }
  };

  const handleDownloadPdf = () => {
    if (pdfDownloadUrl) {
      window.open(pdfDownloadUrl, '_blank');
    }
  };

  const handleDirectPrint = async () => {
    try {
      const structured = toStructuredData(formData);
      const res = await fetch('/api/preview', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          data: structured,
          layout_overrides: layoutOverridesRef?.current || null,
        }),
      });
      if (res.ok) {
        const data = await res.json();
        const printWindow = window.open('', '_blank');
        if (printWindow) {
          printWindow.document.write(data.html);
          printWindow.document.close();
          printWindow.focus();
          setTimeout(() => {
            printWindow.print();
          }, 400);
        }
      }
    } catch (err) {
      console.error('Direct print error:', err);
    }
  };

  return (
    <div className="validation-export-section">
      {isOverflowing && (
        <div className="preview-overflow-banner" style={{ marginBottom: '12px' }}>
          ⚠️ <strong>Page Overflow:</strong> Your text exceeds 1 A4 page even at maximum compression. Shorten a few bullet points so nothing is cut off in the PDF.
        </div>
      )}

      {/* PDF Download Button (Glassmorphic 1-Click PDF Download) */}
      <button
        type="button"
        className="voltare-btn vb-download-glass-btn"
        disabled={!allRequiredDone || isGenerating || isOverflowing}
        onClick={handleGeneratePdf}
        title={allRequiredDone ? 'Download official single-page PDF' : 'Complete all 5 required sections above to unlock PDF download'}
      >
        {isGenerating ? (
          <>
            <span className="spinner"></span>
            <span>Generating &amp; Downloading PDF...</span>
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

      {!allRequiredDone && !isOverflowing && pendingReasons.length > 0 && (
        <div className="vb-download-hint">
          Complete {pendingReasons.map((r) => r.split(':')[0]).join(', ')} to unlock PDF download.
        </div>
      )}

      {pdfReady && (
        <div className="friendly-success-box" style={{ marginTop: '12px' }}>
          <span>✅</span>
          <div><strong>Downloaded!</strong> Your official single-page PDF resume has been downloaded.</div>
        </div>
      )}

      {generationError && (
        <div className="validation-error" style={{ marginTop: '12px' }}>
          ⚠️ {generationError}
        </div>
      )}
    </div>
  );
}
