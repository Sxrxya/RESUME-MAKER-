import React, { useRef, useState, useEffect, useLayoutEffect } from 'react';
import { normalizeMonthAbbreviations } from '../constants/limits';

function buildStandardVars(ratio) {
  const r = Math.min(1, Math.max(0, ratio));
  const lerp = (a, b) => a + (b - a) * r;
  return {
    '--resume-font-size': `${lerp(10.0, 11.6).toFixed(2)}pt`,
    '--resume-line-height': `${lerp(1.16, 1.44).toFixed(2)}`,
    '--resume-section-margin-top': `${lerp(6.0, 22.0).toFixed(1)}pt`,
    '--resume-section-body-margin': `${lerp(2.5, 6.5).toFixed(1)}pt`,
    '--resume-entry-margin-bottom': `${lerp(2.5, 12.0).toFixed(1)}pt`,
    '--resume-bullet-margin-bottom': `${lerp(0.5, 4.5).toFixed(1)}pt`,
    '--resume-content-padding': `${Math.round(lerp(26, 38))}pt 36pt ${Math.round(lerp(18, 30))}pt 21pt`,
    '--resume-summary-margin-bottom': `${lerp(2.0, 6.0).toFixed(1)}pt`,
  };
}

function buildExtraSpaciousVars(ratio) {
  const r = Math.min(1, Math.max(0, ratio));
  const lerp = (a, b) => a + (b - a) * r;
  return {
    '--resume-font-size': `${lerp(11.6, 11.8).toFixed(2)}pt`,
    '--resume-line-height': `${lerp(1.44, 1.56).toFixed(2)}`,
    '--resume-section-margin-top': `${lerp(22.0, 38.0).toFixed(1)}pt`,
    '--resume-section-body-margin': `${lerp(6.5, 10.0).toFixed(1)}pt`,
    '--resume-entry-margin-bottom': `${lerp(12.0, 20.0).toFixed(1)}pt`,
    '--resume-bullet-margin-bottom': `${lerp(4.5, 8.0).toFixed(1)}pt`,
    '--resume-content-padding': `${Math.round(lerp(38, 44))}pt 36pt ${Math.round(lerp(30, 36))}pt 21pt`,
    '--resume-summary-margin-bottom': `${lerp(6.0, 10.0).toFixed(1)}pt`,
  };
}

function buildCompressedVars(ratio) {
  const r = Math.min(1, Math.max(0, ratio));
  const lerp = (a, b) => a + (b - a) * r;
  return {
    '--resume-font-size': `${lerp(10.0, 8.8).toFixed(2)}pt`,
    '--resume-line-height': `${lerp(1.16, 1.07).toFixed(2)}`,
    '--resume-section-margin-top': `${lerp(6.0, 3.0).toFixed(1)}pt`,
    '--resume-section-body-margin': `${lerp(2.5, 1.5).toFixed(1)}pt`,
    '--resume-entry-margin-bottom': `${lerp(2.5, 1.0).toFixed(1)}pt`,
    '--resume-bullet-margin-bottom': `${lerp(0.5, 0.0).toFixed(1)}pt`,
    '--resume-content-padding': `${Math.round(lerp(26, 18))}pt ${Math.round(lerp(36, 30))}pt ${Math.round(lerp(18, 12))}pt 21pt`,
    '--resume-summary-margin-bottom': `${lerp(2.0, 1.0).toFixed(1)}pt`,
  };
}

function applyVarsToDoc(docEl, vars) {
  if (!docEl || !vars) return;
  Object.entries(vars).forEach(([k, v]) => docEl.style.setProperty(k, v));
}

export default function LiveResumePreview({ data, watermarkBase64 = "", onLayoutComputed, onOverflowChange, displayZoom = 1 }) {
  const previewContainerRef = useRef(null);
  const docRef = useRef(null);
  const contentRef = useRef(null);
  const [scale, setScale] = useState(1);
  const [isAutoFitActive, setIsAutoFitActive] = useState(false);
  const [isOverflowing, setIsOverflowing] = useState(false);

  // Auto-scale preview sheet to fit device screen width cleanly
  useEffect(() => {
    const updateScale = () => {
      if (previewContainerRef.current) {
        const containerWidth = previewContainerRef.current.clientWidth - 16;
        const docWidthPx = 596 * (96 / 72); // ~794.67px
        if (containerWidth < docWidthPx && containerWidth > 120) {
          setScale(containerWidth / docWidthPx);
        } else {
          setScale(1);
        }
      }
    };

    updateScale();
    window.addEventListener('resize', updateScale);
    return () => window.removeEventListener('resize', updateScale);
  }, []);

  const firstName = data.first_name || "";
  const secondName = data.second_name || "";
  const nameDisplay = `${firstName} ${secondName}`.trim();

  const city = data.city_country || "";
  const linkedin = data.linkedin_url || "";
  const phone = data.phone || "";
  const email = data.email || "";

  // Contact line items
  const contactParts = [];
  if (city) contactParts.push(<span key="city">{city}</span>);
  if (linkedin) {
    contactParts.push(
      <a
        key="linkedin"
        href={`https://${linkedin}`}
        target="_blank"
        rel="noopener noreferrer"
        style={{ color: '#0000ff', textDecoration: 'underline' }}
      >
        {linkedin}
      </a>
    );
  }
  if (phone) contactParts.push(<span key="phone">{phone}</span>);
  if (email) {
    contactParts.push(
      <a
        key="email"
        href={`mailto:${email}`}
        style={{ color: '#0000ff', textDecoration: 'underline' }}
      >
        {email}
      </a>
    );
  }

  // Education entries (Requirement 4 & 5: omit empty entries; degree near institution on Row 1, specialization below on Row 2)
  const eduEntries = [1, 2, 3].map((idx) => {
    const uni = data[`edu_${idx}_university`] || "";
    const eduCity = data[`edu_${idx}_city`] || "";
    const program = data[`edu_${idx}_program`] || "";
    const gpa = data[`edu_${idx}_gpa`] || "";
    const eduStart = normalizeMonthAbbreviations((data[`edu_${idx}_start`] || "").trim());
    const eduEnd = normalizeMonthAbbreviations((data[`edu_${idx}_end`] || "").trim());
    const legacyGrad = normalizeMonthAbbreviations((data[`edu_${idx}_date`] || "").trim());
    const gradDate = (eduStart || eduEnd) ? [eduStart, eduEnd].filter(Boolean).join(" – ") : legacyGrad;
    const courses = data[`edu_${idx}_courses`] || "";

    if (!uni && !program && !eduCity) return null;

    // Row 1: Degree beside Institution Name
    const instParts = [];
    if (uni) instParts.push(<strong key="uni">{uni}</strong>);
    if (program) instParts.push(<em key="prog">{program}</em>);

    return (
      <div key={`edu-${idx}`} className="resume-edu-entry">
        <div className="resume-entry-row">
          <span className="resume-entry-left">
            {instParts.map((part, i) => (
              <React.Fragment key={i}>
                {part}
                {i < instParts.length - 1 && " — "}
              </React.Fragment>
            ))}
          </span>
          <span className="resume-entry-right">
            <strong>{eduCity}</strong>
          </span>
        </div>
        <div className="resume-entry-row">
          <span className="resume-entry-left">
            {courses && <em>{courses}</em>}
            {courses && gpa && "  "}
            {gpa && <span>{gpa}</span>}
          </span>
          <span className="resume-entry-right">
            <strong>
              <em>{gradDate}</em>
            </strong>
          </span>
        </div>
      </div>
    );
  }).filter(Boolean);

  // Research entries (Requirement 3 & 4: skip unused entries)
  const resEntries = [1, 2, 3].map((idx) => {
    const title = data[`res_${idx}_title`] || "";
    const org = data[`res_${idx}_org`] || "";
    const location = data[`res_${idx}_location`] || "";
    const additional = data[`res_${idx}_additional`] || "";
    const start = normalizeMonthAbbreviations(data[`res_${idx}_start`] || "");
    const end = normalizeMonthAbbreviations(data[`res_${idx}_end`] || "");
    const b1 = data[`res_${idx}_b1`] || "";
    const b2 = data[`res_${idx}_b2`] || "";

    if (!title && !org && !b1 && !b2) return null;

    const dates = start || end ? `${start} – ${end}` : "";
    const orgLocation = [org, location].filter(Boolean).join(", ");

    return (
      <div key={`res-${idx}`} className="resume-research-entry">
        <div className="resume-entry-row">
          <span className="resume-entry-left">
            {title && <strong>{title}</strong>}
            {title && orgLocation && ", "}
            {orgLocation && <em>{orgLocation}</em>}
          </span>
          <span className="resume-entry-right">
            <strong>{dates}</strong>
          </span>
        </div>
        {additional && (
          <div className="resume-additional-info">
            <em>{additional}</em>
          </div>
        )}
        {b1 && <div className="resume-bullet">● {b1}</div>}
        {b2 && <div className="resume-bullet">● {b2}</div>}
      </div>
    );
  }).filter(Boolean);

  // Professional experience entries (skip unused entries)
  const expEntries = [
    { idx: 1, bullets: [data.exp_1_b1] },
    { idx: 2, bullets: [data.exp_2_b1, data.exp_2_b2] },
    { idx: 3, bullets: [data.exp_3_b1] },
  ].map(({ idx, bullets }) => {
    const company = data[`exp_${idx}_company`] || "";
    const domain = data[`exp_${idx}_domain`] || "";
    const role = data[`exp_${idx}_role`] || "";
    const start = normalizeMonthAbbreviations(data[`exp_${idx}_start`] || "");
    const end = normalizeMonthAbbreviations(data[`exp_${idx}_end`] || "");
    const validBullets = bullets.filter(Boolean);

    if (!company && !role && validBullets.length === 0) return null;

    const dates = start || end ? `${start} – ${end}` : "";
    const roleDetails = [domain, role].filter(Boolean).join(", ");

    return (
      <div key={`exp-${idx}`} className="resume-experience-entry">
        <div className="resume-entry-row">
          <span className="resume-entry-left">
            {company && <strong>{company}</strong>}
            {company && roleDetails && ", "}
            {roleDetails && <em>{roleDetails}</em>}
          </span>
          <span className="resume-entry-right">
            <strong>{dates}</strong>
          </span>
        </div>
        {validBullets.map((b, bIdx) => (
          <div key={`exp-${idx}-b-${bIdx}`} className="resume-bullet">
            ● {b}
          </div>
        ))}
      </div>
    );
  }).filter(Boolean);

  // Achievement and Leadership
  const awards = data.awards || "";
  let lead1 = data.leadership_1 || "";
  let lead2 = data.leadership_2 || "";
  const achievement = data.achievement || "";
  let comm1 = data.community_1 || "";
  let comm2 = data.community_2 || "";
  const interests = data.interests || "";

  if (lead1 && !lead1.toLowerCase().startsWith("leadership")) {
    lead1 = `Leadership: (i)${lead1}`;
  }
  if (lead2 && !lead2.startsWith("(ii)")) {
    lead2 = `(ii)${lead2}`;
  }
  if (comm1 && !comm1.toLowerCase().startsWith("community")) {
    comm1 = `Community: (i) ${comm1}`;
  }
  if (comm2 && !comm2.startsWith("(ii)")) {
    comm2 = `(ii)${comm2}`;
  }

  const formatAchLine = (text) => {
    if (!text) return null;
    const colonIdx = text.indexOf(":");
    if (colonIdx > 0 && colonIdx <= 65) {
      return (
        <>
          <strong>{text.slice(0, colonIdx + 1)}</strong>
          {text.slice(colonIdx + 1)}
        </>
      );
    }
    return text;
  };
  const hasAchievements = Boolean(awards || lead1 || lead2 || achievement || comm1 || comm2 || interests);
  const hasSummary = Boolean(data.summary || data.skills);

  const watermarkSrc = watermarkBase64
    ? `data:image/png;base64,${watermarkBase64}`
    : "/original_watermark.png";

  const docBaseWidthPx = 596 * (96 / 72);
  const docBaseHeightPx = 842 * (96 / 72);

  // Calculate content volume / estimated lines for dynamic scaling
  let totalLines = 0;
  if (data.first_name || data.second_name) totalLines += 2;
  if (data.city_country || data.linkedin_url || data.phone || data.email) totalLines += 1;
  if (data.summary) totalLines += Math.max(1, Math.floor(data.summary.length / 110) + 1);
  if (data.skills) totalLines += Math.max(1, Math.floor(data.skills.length / 110) + 1);

  for (let i = 1; i <= 3; i++) {
    if (data[`edu_${i}_university`] || data[`edu_${i}_program`]) {
      totalLines += 3;
      if (data[`edu_${i}_courses`]) totalLines += 1;
    }
  }

  for (let i = 1; i <= 3; i++) {
    if (data[`res_${i}_title`] || data[`res_${i}_org`] || data[`res_${i}_b1`]) {
      totalLines += 2;
      if (data[`res_${i}_b1`]) totalLines += Math.max(1, Math.floor(data[`res_${i}_b1`].length / 110) + 1);
      if (data[`res_${i}_b2`]) totalLines += Math.max(1, Math.floor(data[`res_${i}_b2`].length / 110) + 1);
    }
  }

  for (let i = 1; i <= 3; i++) {
    if (data[`exp_${i}_company`] || data[`exp_${i}_role`] || data[`exp_${i}_b1`]) {
      totalLines += 2;
      if (data[`exp_${i}_b1`]) totalLines += Math.max(1, Math.floor(data[`exp_${i}_b1`].length / 110) + 1);
      if (data[`exp_${i}_b2`]) totalLines += Math.max(1, Math.floor(data[`exp_${i}_b2`].length / 110) + 1);
    }
  }

  ['awards', 'leadership_1', 'leadership_2', 'achievement', 'community_1', 'community_2', 'interests'].forEach((k) => {
    if (data[k]) totalLines += Math.max(1, Math.floor(data[k].length / 110) + 1);
  });

  const effectiveLines = isAutoFitActive ? Math.min(totalLines, 20) : totalLines;

  const densityStyles = buildStandardVars(0);

  // Measure actual rendered height of .resume-content inside 842pt A4 .resume-doc
  useLayoutEffect(() => {
    const docEl = docRef.current;
    const contentEl = contentRef.current;
    if (!docEl || !contentEl) return;

    const baselineVars = buildStandardVars(0);
    applyVarsToDoc(docEl, baselineVars);

    const pageHeight = docEl.clientHeight || (842 * (96 / 72));
    const measureContentHeight = () => {
      const cs = window.getComputedStyle(contentEl);
      const pb = parseFloat(cs.paddingBottom) || 24;
      const children = contentEl.children;
      if (!children || children.length === 0) return 0;
      const last = children[children.length - 1];
      // Unscaled DOM offsetTop + offsetHeight ignores .resume-content's forced height:100%
      const measured = last.offsetTop + last.offsetHeight + pb;
      return contentEl.scrollHeight > pageHeight + 2
        ? Math.max(measured, contentEl.scrollHeight)
        : measured;
    };

    const naturalHeight = measureContentHeight();
    const coverageRatio = naturalHeight / pageHeight;
    const remaining = pageHeight - naturalHeight;

    let chosenVars = baselineVars;
    let overflowing = false;

    if (remaining < -2) {
      // Compress iteratively to fit 1 A4 page
      let low = 0;
      let high = 1;
      let bestVars = buildCompressedVars(1);
      let fitted = false;

      for (let i = 0; i < 8; i++) {
        const mid = (low + high) / 2;
        const candidate = buildCompressedVars(mid);
        applyVarsToDoc(docEl, candidate);
        if (measureContentHeight() <= pageHeight - 2) {
          bestVars = candidate;
          fitted = true;
          high = mid;
        } else {
          low = mid;
        }
      }
      chosenVars = bestVars;
      applyVarsToDoc(docEl, chosenVars);
      if (!fitted && measureContentHeight() > pageHeight + 2) {
        overflowing = true;
      }
    } else if (remaining > 16) {
      let low = 0;
      let high = 1;
      let bestVars = baselineVars;
      const safeCeiling = pageHeight - 16;

      for (let i = 0; i < 8; i++) {
        const mid = (low + high) / 2;
        const candidate = buildStandardVars(mid);
        applyVarsToDoc(docEl, candidate);
        if (measureContentHeight() <= safeCeiling) {
          bestVars = candidate;
          low = mid;
        } else {
          high = mid;
        }
      }
      chosenVars = bestVars;
      applyVarsToDoc(docEl, chosenVars);
      if (pageHeight - measureContentHeight() > 40) {
        let lowS = 0;
        let highS = 1;
        let bestS = bestVars;
        for (let k = 0; k < 8; k++) {
          const midS = (lowS + highS) / 2;
          const candS = buildExtraSpaciousVars(midS);
          applyVarsToDoc(docEl, candS);
          if (measureContentHeight() <= safeCeiling) {
            bestS = candS;
            lowS = midS;
          } else {
            highS = midS;
          }
        }
        chosenVars = bestS;
      }
    }

    applyVarsToDoc(docEl, chosenVars);
    setIsOverflowing(overflowing);
    if (onOverflowChange) {
      onOverflowChange(overflowing);
    }

    if (onLayoutComputed) {
      onLayoutComputed({
        font_size: chosenVars['--resume-font-size'],
        line_height: chosenVars['--resume-line-height'],
        section_margin_top: chosenVars['--resume-section-margin-top'],
        section_body_margin: chosenVars['--resume-section-body-margin'],
        entry_margin_bottom: chosenVars['--resume-entry-margin-bottom'],
        bullet_margin_bottom: chosenVars['--resume-bullet-margin-bottom'],
        content_padding: chosenVars['--resume-content-padding'],
        summary_margin_bottom: chosenVars['--resume-summary-margin-bottom'],
      });
    }
  }, [data, isAutoFitActive, scale, onLayoutComputed, onOverflowChange]);

  const effectiveScale = scale * displayZoom;

  return (
    <div ref={previewContainerRef} className="preview-scaler-wrapper">
      <div
        className="preview-scale-wrapper"
        style={{
          width: `${docBaseWidthPx * effectiveScale}px`,
          height: `${docBaseHeightPx * effectiveScale}px`,
          position: 'relative',
          overflow: 'hidden',
          display: 'flex',
          justifyContent: 'center',
          boxShadow: '0 4px 25px rgba(0, 0, 0, 0.4)',
        }}
      >
        <div
          className="preview-sheet"
          style={{
            transform: `scale(${effectiveScale})`,
            transformOrigin: 'top left',
            width: '596pt',
            height: '842pt',
            position: 'absolute',
            top: 0,
            left: 0,
          }}
        >
          <div ref={docRef} className="resume-doc" style={densityStyles}>
            {watermarkSrc && (
              <div className="resume-watermark">
                <img src={watermarkSrc} alt="watermark" />
              </div>
            )}

            <div ref={contentRef} className="resume-content">
              {/* NAME */}
              <div className="resume-name">{nameDisplay}</div>

              {/* CONTACT */}
              {contactParts.length > 0 && (
                <div className="resume-contact-info">
                  {contactParts.map((part, i) => (
                    <React.Fragment key={i}>
                      {part}
                      {i < contactParts.length - 1 && " | "}
                    </React.Fragment>
                  ))}
                </div>
              )}

              {/* PROFESSIONAL SUMMARY (Adaptive) */}
              {hasSummary && (
                <>
                  <div className="resume-section-heading">PROFESSIONAL SUMMARY</div>
                  <div className="resume-section-body">
                    {data.summary && (
                      <div className="resume-summary-text">{data.summary}</div>
                    )}
                    {data.skills && (
                      <div className="resume-skills-line">
                        <strong>Skills:</strong> {data.skills}
                      </div>
                    )}
                  </div>
                </>
              )}

              {/* EDUCATION (Adaptive) */}
              {eduEntries.length > 0 && (
                <>
                  <div className="resume-section-heading">EDUCATION</div>
                  <div className="resume-section-body">{eduEntries}</div>
                </>
              )}

              {/* RESEARCH/PROJECT EXPERIENCE (Adaptive) */}
              {resEntries.length > 0 && (
                <>
                  <div className="resume-section-heading">RESEARCH/PROJECT EXPERIENCE</div>
                  <div className="resume-section-body">{resEntries}</div>
                </>
              )}

              {/* PROFESSIONAL EXPERIENCE (Adaptive) */}
              {expEntries.length > 0 && (
                <>
                  <div className="resume-section-heading">PROFESSIONAL EXPERIENCE</div>
                  <div className="resume-section-body">{expEntries}</div>
                </>
              )}

              {/* ACHIEVEMENT AND LEADERSHIP (Adaptive) */}
              {hasAchievements && (
                <>
                  <div className="resume-section-heading">ACHIEVEMENT AND LEADERSHIP</div>
                  <div className="resume-section-body">
                    {awards && (
                      <div className="resume-ach-line">
                        <strong>Awards:</strong> {awards}
                      </div>
                    )}
                    {lead1 && <div className="resume-ach-line">{formatAchLine(lead1)}</div>}
                    {lead2 && <div className="resume-ach-line">{formatAchLine(lead2)}</div>}
                    {achievement && (
                      <div className="resume-ach-line">
                        <strong>Achievement:</strong> {achievement}
                      </div>
                    )}
                    {comm1 && <div className="resume-ach-line">{formatAchLine(comm1)}</div>}
                    {comm2 && <div className="resume-ach-line">{formatAchLine(comm2)}</div>}
                    {interests && (
                      <div className="resume-ach-line">
                        <strong>Interests :</strong> {interests}
                      </div>
                    )}
                  </div>
                </>
              )}
            </div>
          </div>
        </div>
      </div>

      {isOverflowing && (
        <div className="preview-overflow-banner">
          ⚠️ <strong>Page Overflow:</strong> Content exceeds 1 A4 page and would be cut off. Shorten a few bullet points before exporting PDF.
        </div>
      )}
    </div>
  );
}
