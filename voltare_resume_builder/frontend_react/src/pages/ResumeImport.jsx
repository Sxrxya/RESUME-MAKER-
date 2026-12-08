import React, { useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import Header from '../components/Header';
import Footer from '../components/Footer';

const MAX_FILE_SIZE = 10 * 1024 * 1024;
const CATEGORY_LABELS = {
  strict: 'Strict Format',
  technical: 'Technical Format',
  non_technical: 'Non-Technical Format',
};

function formatFileSize(size) {
  if (size < 1024 * 1024) return `${Math.max(1, Math.round(size / 1024))} KB`;
  return `${(size / (1024 * 1024)).toFixed(1)} MB`;
}

function getResumeData(analysis, category) {
  return analysis?.data_by_category?.[category] || {};
}

function makeDownloadName(analysis, category) {
  const data = getResumeData(analysis, category);
  const personal = category === 'strict' ? data.personal_info : data.personal;
  const first = personal?.first_name || '';
  const last = category === 'strict' ? personal?.second_name || '' : personal?.last_name || '';
  const safeName = `${first}_${last}`.replace(/[^a-z0-9_-]+/gi, '_').replace(/^_+|_+$/g, '');
  return `Resume_${safeName || 'Candidate'}.pdf`;
}

async function responseError(response) {
  const result = await response.json().catch(() => ({}));
  const detail = result.detail;
  if (typeof detail === 'string') return detail;
  if (detail && typeof detail.message === 'string') return detail.message;
  return 'The request could not be completed. Please try again.';
}

async function requestTemplatePreview(analysis, category) {
  const response = await fetch('/api/resume-import/preview', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      category,
      data: getResumeData(analysis, category),
    }),
  });
  if (!response.ok) throw new Error(await responseError(response));
  const result = await response.json();
  return result.html;
}

export default function ResumeImport() {
  const navigate = useNavigate();
  const fileInputRef = useRef(null);
  const [file, setFile] = useState(null);
  const [stage, setStage] = useState('empty');
  const [analysis, setAnalysis] = useState(null);
  const [formatPreference, setFormatPreference] = useState('auto');
  const [selectedCategory, setSelectedCategory] = useState('');
  const [previewHtml, setPreviewHtml] = useState('');
  const [errorMessage, setErrorMessage] = useState('');
  const [isDragging, setIsDragging] = useState(false);

  const selectFile = (selectedFile) => {
    if (!selectedFile) return;
    const extension = selectedFile.name.split('.').pop()?.toLowerCase();
    if (!['pdf', 'docx'].includes(extension)) {
      setErrorMessage('Unsupported file format. Please select a PDF or DOCX resume.');
      return;
    }
    if (selectedFile.size > MAX_FILE_SIZE) {
      setErrorMessage('The file is larger than the 10 MB upload limit.');
      return;
    }
    if (selectedFile.size === 0) {
      setErrorMessage('The selected file is empty. Choose another resume.');
      return;
    }

    setFile(selectedFile);
    setStage('selected');
    setAnalysis(null);
    setSelectedCategory('');
    setPreviewHtml('');
    setErrorMessage('');
  };

  const handleAnalyze = async () => {
    if (!file) return;
    setStage('analyzing');
    setErrorMessage('');
    const formData = new FormData();
    formData.append('file', file);

    try {
      const response = await fetch('/api/resume-import/analyze', {
        method: 'POST',
        body: formData,
      });
      if (!response.ok) throw new Error(await responseError(response));

      const result = await response.json();
      setAnalysis(result);
      if (formatPreference !== 'auto') {
        setSelectedCategory(formatPreference);
        const html = await requestTemplatePreview(result, formatPreference);
        setPreviewHtml(html);
        setStage('preview');
        return;
      }

      setSelectedCategory(result.category || '');
      if (result.needs_confirmation || !result.preview_html) {
        setStage('review');
      } else {
        setPreviewHtml(result.preview_html);
        setStage('preview');
      }
    } catch (error) {
      setStage('selected');
      setErrorMessage(error.message || 'Resume analysis failed. Please try another file.');
    }
  };

  const handleConfirmCategory = async () => {
    if (!analysis || !selectedCategory) {
      setErrorMessage('Choose a resume format to continue.');
      return;
    }
    setStage('rendering');
    setErrorMessage('');

    try {
      const html = await requestTemplatePreview(analysis, selectedCategory);
      setPreviewHtml(html);
      setStage('preview');
    } catch (error) {
      setStage('review');
      setErrorMessage(error.message || 'The resume preview could not be generated.');
    }
  };

  const handleDownload = async () => {
    if (!analysis || !selectedCategory) return;
    setStage('downloading');
    setErrorMessage('');

    try {
      const response = await fetch('/api/resume-import/download', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          category: selectedCategory,
          data: getResumeData(analysis, selectedCategory),
        }),
      });
      if (!response.ok) throw new Error(await responseError(response));

      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = makeDownloadName(analysis, selectedCategory);
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
      setStage('preview');
    } catch (error) {
      setStage('preview');
      setErrorMessage(error.message || 'The resume PDF could not be generated.');
    }
  };

  const downloadOriginal = () => {
    if (!file) return;
    const url = URL.createObjectURL(file);
    const link = document.createElement('a');
    link.href = url;
    link.download = file.name;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  };

  const startOver = () => {
    setFile(null);
    setAnalysis(null);
    setFormatPreference('auto');
    setSelectedCategory('');
    setPreviewHtml('');
    setErrorMessage('');
    setStage('empty');
    if (fileInputRef.current) fileInputRef.current.value = '';
  };

  const isBusy = ['analyzing', 'rendering', 'downloading'].includes(stage);

  return (
    <div className="app-container resume-import-page">
      <Header subtitle="Resume Import & Analysis" />
      <button
        type="button"
        className="back-to-formats-btn resume-import-back-btn"
        onClick={() => navigate('/')}
      >
        ← Back to formats
      </button>

      <main className="resume-import-main">
        <div className="resume-import-heading">
          <h1>Build from your existing resume</h1>
          <p>Upload a PDF or DOCX to organize your experience in the closest matching Voltare format.</p>
        </div>

        <section className="resume-import-panel" aria-label="Resume upload and analysis">
          <input
            ref={fileInputRef}
            className="resume-import-file-input"
            type="file"
            accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            onChange={(event) => selectFile(event.target.files?.[0])}
          />

          {!file && (
            <div
              className={`resume-import-dropzone ${isDragging ? 'dragging' : ''}`}
              onDragOver={(event) => {
                event.preventDefault();
                setIsDragging(true);
              }}
              onDragLeave={() => setIsDragging(false)}
              onDrop={(event) => {
                event.preventDefault();
                setIsDragging(false);
                selectFile(event.dataTransfer.files?.[0]);
              }}
            >
              <span className="resume-import-upload-icon" aria-hidden="true">📄</span>
              <h2>Select your resume</h2>
              <p>Drag and drop a file here, or choose one from your device.</p>
              <button
                type="button"
                className="voltare-btn resume-import-secondary-btn"
                onClick={() => fileInputRef.current?.click()}
              >
                Choose PDF or DOCX
              </button>
              <span className="resume-import-file-hint">PDF or DOCX · 10 MB maximum</span>
            </div>
          )}

          {file && (
            <div className="resume-import-file-card">
              <div className="resume-import-file-details">
                <span className="resume-import-file-icon" aria-hidden="true">📄</span>
                <div>
                  <strong className="resume-import-filename">{file.name}</strong>
                  <span>{file.name.split('.').pop()?.toUpperCase()} · {formatFileSize(file.size)}</span>
                </div>
              </div>
              <div className="resume-import-file-actions">
                <button
                  type="button"
                  className="resume-import-text-btn"
                  onClick={() => fileInputRef.current?.click()}
                  disabled={isBusy}
                >
                  Replace file
                </button>
                <button
                  type="button"
                  className="resume-import-text-btn"
                  onClick={startOver}
                  disabled={isBusy}
                >
                  Remove
                </button>
              </div>
            </div>
          )}

          {(stage === 'empty' || stage === 'selected') && (
            <label className="resume-import-category-label resume-import-format-choice" htmlFor="resume-import-format">
              Output resume format
              <select
                id="resume-import-format"
                value={formatPreference}
                onChange={(event) => setFormatPreference(event.target.value)}
              >
                <option value="auto">Choose automatically (recommended)</option>
                {Object.entries(CATEGORY_LABELS).map(([value, label]) => (
                  <option key={value} value={value}>{label}</option>
                ))}
              </select>
              <span className="resume-import-format-hint">
                You can choose a template now or let the resume content guide the selection.
              </span>
            </label>
          )}

          {errorMessage && <div className="resume-import-error" role="alert">{errorMessage}</div>}

          {stage === 'selected' && (
            <div className="resume-import-action-row">
              <p>Your original file will remain unchanged.</p>
              <button type="button" className="voltare-btn" onClick={handleAnalyze}>
                Analyze resume
              </button>
            </div>
          )}

          {stage === 'analyzing' && (
            <div className="resume-import-processing" role="status" aria-live="polite">
              <span className="resume-import-spinner" aria-hidden="true" />
              <div>
                <strong>Reviewing your resume…</strong>
                <p>Checking the content and organizing the details for your preview.</p>
              </div>
            </div>
          )}

          {stage === 'rendering' && (
            <div className="resume-import-processing" role="status" aria-live="polite">
              <span className="resume-import-spinner" aria-hidden="true" />
              <div>
                <strong>Preparing your preview…</strong>
                <p>Applying the selected existing resume format to the extracted information.</p>
              </div>
            </div>
          )}

          {stage === 'downloading' && (
            <div className="resume-import-processing" role="status" aria-live="polite">
              <span className="resume-import-spinner" aria-hidden="true" />
              <div>
                <strong>Generating your PDF…</strong>
                <p>Your original upload is not modified.</p>
              </div>
            </div>
          )}

          {stage === 'review' && analysis && (
            <div className="resume-import-review">
              <div>
                <span className="resume-import-eyebrow">Classification needs review</span>
                <h2>
                  {analysis.category
                    ? `Suggested: ${CATEGORY_LABELS[analysis.category]}`
                    : 'Choose the closest resume format'}
                </h2>
                <p>
                  We couldn't confidently choose a template automatically.
                  Confirm the suggested format or choose another one to continue.
                </p>
              </div>
              <label className="resume-import-category-label" htmlFor="resume-import-category">
                Resume format
                <select
                  id="resume-import-category"
                  value={selectedCategory}
                  onChange={(event) => setSelectedCategory(event.target.value)}
                >
                  <option value="">Select a format</option>
                  {Object.entries(CATEGORY_LABELS).map(([value, label]) => (
                    <option key={value} value={value}>{label}</option>
                  ))}
                </select>
              </label>
              <button type="button" className="voltare-btn" onClick={handleConfirmCategory}>
                Apply format and preview
              </button>
            </div>
          )}

        </section>

        {stage === 'preview' && previewHtml && (
          <section className="resume-import-preview-section" aria-label="Generated resume preview">
            <div className="resume-import-preview-header">
              <div>
                <span className="resume-import-eyebrow">Generated preview</span>
                <h2>{CATEGORY_LABELS[selectedCategory]}</h2>
                <p>Compare the extracted information with your original before downloading.</p>
              </div>
              <div className="resume-import-preview-actions">
                <button type="button" className="resume-import-secondary-action" onClick={downloadOriginal}>
                  Download original
                </button>
                <button type="button" className="voltare-btn" onClick={handleDownload}>
                  Download resume PDF
                </button>
              </div>
            </div>
            <iframe
              className="resume-import-preview-frame"
              title="Generated resume preview"
              srcDoc={previewHtml}
              sandbox=""
            />
            <button type="button" className="resume-import-text-btn" onClick={startOver}>
              Start with another resume
            </button>
          </section>
        )}
      </main>
      <Footer />
    </div>
  );
}
