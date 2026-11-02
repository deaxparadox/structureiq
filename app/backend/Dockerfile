# python:3.11.0-slim (Debian 11 "bullseye") is EOL -- its own mirrors 404 and ODA File
# Converter's current build needs a newer libstdc++ ABI than bullseye ships. bookworm
# (Debian 12, still supported) has both a live mirror and everything ODA needs natively,
# so no mirror rewrite or cross-release backporting is needed here at all.
FROM python:3.11-slim-bookworm

RUN apt-get update && apt-get install -y \
    poppler-utils \
    libgl1 \
    libglib2.0-0 \
    libgomp1 \
    xvfb \
    curl \
    libopengl0 \
    libxkbcommon0 \
    libxkbcommon-x11-0 \
    libegl1 \
    libdbus-1-3 \
    && rm -rf /var/lib/apt/lists/*

# ODA File Converter (DWG -> DXF). Needs apt lists refreshed so its runtime deps resolve.
RUN apt-get update && \
    curl -fsSL -o /tmp/oda.deb "https://www.opendesign.com/guestfiles/get?filename=ODAFileConverter_QT6_lnxX64_11dll.deb" && \
    apt-get install -y /tmp/oda.deb && \
    rm -f /tmp/oda.deb && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /backend

COPY requirements.txt .
# Install PaddlePaddle from official mirror first, then pin it so paddleocr cannot override
RUN pip install --no-cache-dir paddlepaddle==3.2.0 \
    -i https://www.paddlepaddle.org.cn/packages/stable/cpu/ && \
    echo "paddlepaddle==3.2.0" > /tmp/paddle_constraints.txt
RUN pip install --no-cache-dir -r requirements.txt -c /tmp/paddle_constraints.txt

COPY . .

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8037"]
