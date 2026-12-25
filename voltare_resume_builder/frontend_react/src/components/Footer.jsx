import React from 'react';
import { useNavigate } from 'react-router-dom';

export default function Footer() {
  const navigate = useNavigate();

  const handleAdminNavigation = (e) => {
    e.preventDefault();
    navigate('/admin');
  };

  return (
    <footer className="voltare-footer">
      <div className="voltare-footer-inner">
        <div className="voltare-footer-text">
          VOLTARE — Official Resume Builder &nbsp;|&nbsp;{' '}
          All Resumes Follow The Standardized Voltare Format &nbsp;|&nbsp;{' '}
          <a href="https://www.voltare.in/" target="_blank" rel="noopener noreferrer">
            voltare.in
          </a>
        </div>
        <div className="voltare-footer-brand-corner">
          <a
            href="https://mail.google.com/mail/?view=cm&fs=1&to=connect@voltare.in"
            target="_blank"
            rel="noopener noreferrer"
            className="voltare-footer-support-email"
          >
            connect@voltare.in
          </a>
          <a
            href="/admin"
            className="voltare-footer-logo-link"
            onClick={handleAdminNavigation}
            title="Voltare"
            aria-label="Voltare"
          >
            <img
              src="/company_logo.png"
              alt="Voltare"
              className="voltare-footer-logo"
            />
          </a>
        </div>
      </div>
    </footer>
  );
}
