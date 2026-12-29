# ==============================================================================
# Medhelp Cloud Worker Base Image (ghcr.io/gabrieltrovao12/medhelp-worker:latest)
# Pré-empacota WeasyPrint (Pango/Cairo/HarfBuzz), FFmpeg, PyMuPDF, ReportLab, PyPDF,
# Google Drive/GenAI SDKs e tipografias editoriais (Playfair Display, Inter, Noto)
# para cold start de ~10s no GitHub Actions.
# ==============================================================================
FROM python:3.12-slim-bookworm

LABEL org.opencontainers.image.source="https://github.com/gabrieltrovao12/Medhelp"
LABEL org.opencontainers.image.description="Imagem base dos workers Python do ecossistema Medhelp (WeasyPrint + FFmpeg + Google APIs)"
LABEL org.opencontainers.image.licenses="MIT"

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    LANG=C.UTF-8 \
    LC_ALL=C.UTF-8

# 1. Binários nativos (Pango/Cairo/HarfBuzz para WeasyPrint, FFmpeg para Fase 2, Fontes Noto/Liberation)
RUN apt-get update -qq && apt-get install -y --no-install-recommends \
    ca-certificates \
    curl \
    ffmpeg \
    fontconfig \
    fonts-dejavu-core \
    fonts-liberation \
    fonts-noto-core \
    git \
    libcairo2 \
    libffi8 \
    libgdk-pixbuf-2.0-0 \
    libharfbuzz-subset0 \
    libharfbuzz0b \
    libpango-1.0-0 \
    libpangoft2-1.0-0 \
    shared-mime-info \
    && rm -rf /var/lib/apt/lists/*

# 2. Tipografia Editorial Medhelp embarcada em disco (zero latência e imune a falhas de rede)
RUN mkdir -p /usr/local/share/fonts/medhelp \
    && curl -fsSL --retry 3 \
        "https://raw.githubusercontent.com/google/fonts/main/ofl/playfairdisplay/PlayfairDisplay%5Bwght%5D.ttf" \
        -o "/usr/local/share/fonts/medhelp/PlayfairDisplay-Variable.ttf" \
    && curl -fsSL --retry 3 \
        "https://raw.githubusercontent.com/google/fonts/main/ofl/playfairdisplay/PlayfairDisplay-Italic%5Bwght%5D.ttf" \
        -o "/usr/local/share/fonts/medhelp/PlayfairDisplay-Italic-Variable.ttf" \
    && curl -fsSL --retry 3 \
        "https://raw.githubusercontent.com/google/fonts/main/ofl/inter/Inter%5Bopsz%2Cwght%5D.ttf" \
        -o "/usr/local/share/fonts/medhelp/Inter-Variable.ttf" \
    && curl -fsSL --retry 3 \
        "https://raw.githubusercontent.com/google/fonts/main/ofl/inter/Inter-Italic%5Bopsz%2Cwght%5D.ttf" \
        -o "/usr/local/share/fonts/medhelp/Inter-Italic-Variable.ttf" \
    && chmod 0644 /usr/local/share/fonts/medhelp/*.ttf \
    && fc-cache -f \
    && fc-list | grep -qi "Playfair Display" \
    && fc-list | grep -qi "Inter"

# 3. Pacotes Python instalados globalmente (compatível com montagem de container do GitHub Actions)
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt && rm -f /tmp/requirements.txt

# 4. Smoke test em tempo de build: impede publicação de imagem com WeasyPrint, PyMuPDF, Pydantic v2 ou FFmpeg/FFprobe quebrados
RUN ffmpeg -version >/dev/null \
    && ffprobe -version >/dev/null \
    && python3 -c "import shutil, fitz, markdown, pydantic, pypdf, reportlab, googleapiclient, httpx; from pydantic import BaseModel, TypeAdapter; from google import genai; from weasyprint import HTML, CSS; assert shutil.which('ffmpeg') and shutil.which('ffprobe'), 'FFmpeg/FFprobe ausentes'; assert pydantic.__version__.startswith('2.'), f'Pydantic inesperado: {pydantic.__version__}'; d = fitz.open(); d.new_page(); assert d.page_count == 1; d.close(); pdf = HTML(string='<h1 style=\"font-family: Playfair Display\">Medhelp</h1><p style=\"font-family: Inter\">OK</p>').write_pdf(); assert pdf.startswith(b'%PDF-') and len(pdf) > 1024, 'Smoke test WeasyPrint falhou'"
