FROM python:3.11-slim-trixie

# Set to "false" for a smaller image without Chromium. Such an image can only
# run with PDF_ENGINE=weasyprint, so keep it "true" while Chromium is the fallback.
ARG INSTALL_CHROMIUM=true

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Fetch Debian packages over HTTPS, then install WeasyPrint's native libraries
# and the fallback fonts Playwright installs, so characters missing from the
# resume fonts look the same in both engines.
RUN sed -i 's,http://,https://,g' /etc/apt/sources.list.d/*.sources \
    && apt-get update \
    && apt-get install -y --no-install-recommends \
        libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fontconfig \
        fonts-liberation fonts-freefont-ttf fonts-ipafont-gothic \
        fonts-noto-color-emoji fonts-tlwg-loma-otf fonts-unifont fonts-wqy-zenhei \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt requirements-weasyprint.txt constraints.txt ./
RUN if [ "$INSTALL_CHROMIUM" = "true" ]; then \
        apt-get update && apt-get install -y --no-install-recommends libatomic1 \
        && pip install -r requirements.txt -r requirements-weasyprint.txt -c constraints.txt \
        && playwright install --with-deps chromium \
        && rm -rf /var/lib/apt/lists/*; \
    else \
        grep -v '^playwright' requirements.txt > /tmp/requirements.txt \
        && pip install -r /tmp/requirements.txt -r requirements-weasyprint.txt -c constraints.txt \
        && rm /tmp/requirements.txt; \
    fi \
    && fc-cache -f

# Copy backend, config, templates, and support files
COPY backend ./backend
COPY config ./config
COPY frontend ./frontend
COPY templates ./templates
COPY app.py main.py ./

# "chromium" or "weasyprint"
ENV PDF_ENGINE=chromium

EXPOSE 8000

# exec makes uvicorn PID 1, so it receives SIGTERM and shuts down gracefully
CMD ["sh", "-c", "exec uvicorn backend.api_server:app --host 0.0.0.0 --port ${PORT:-8000}"]
