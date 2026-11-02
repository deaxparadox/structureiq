FROM python:3.11.0-slim

RUN sed -i 's|deb.debian.org/debian-security|archive.debian.org/debian-security|g; s|deb.debian.org/debian|archive.debian.org/debian|g' /etc/apt/sources.list && \
    sed -i '/bullseye-updates/d' /etc/apt/sources.list && \
    apt-get update && apt-get install -y \
    poppler-utils \
    libgl1 \
    libglib2.0-0 \
    libgomp1 \
    xvfb \
    curl \
    && rm -rf /var/lib/apt/lists/*

# ODA File Converter (DWG -> DXF). Needs apt lists refreshed so its runtime deps resolve.
RUN apt-get update && \
    curl -fsSL -o /tmp/oda.deb "https://www.opendesign.com/guestfiles/get?filename=ODAFileConverter_QT6_lnxX64_11dll.deb" && \
    apt-get install -y /tmp/oda.deb && \
    rm -f /tmp/oda.deb && \
    rm -rf /var/lib/apt/lists/*

# This ODA build needs a newer libstdc++ ABI (GLIBCXX_3.4.29) and a few Qt runtime libs
# that bullseye never shipped. Backport those packages from bookworm (newer libstdc++
# releases are additive/backward-ABI-compatible with older ones). Note this transitively
# pulls in bookworm's libc6/gcc-12-base too (apt's dependency resolution, not something
# this RUN asks for directly) -- the image ends up running bookworm's glibc + libstdc++
# + Qt/dbus libs on top of an otherwise-bullseye userspace. Verified this doesn't break
# anything actually exercised here (app.main import + a real PaddleOCR call both still
# work), but a full rebase onto python:3.11-slim-bookworm would be the cleaner fix if
# this ever needs touching again. bullseye's bundled debian-archive-keyring predates
# bookworm's signing key, so fetch the current keyring over HTTPS (pinned to a permanent
# snapshot.debian.org URL, not the live pool, which only keeps current point releases)
# and verify signatures properly instead of marking the source trusted; drop the
# bookworm source after so no other install can pull from it.
RUN curl -fsSL -o /tmp/keyring.deb "https://snapshot.debian.org/file/2b45099ff48b37494894f36aa9708ddb161fa9e3" && \
    dpkg -i /tmp/keyring.deb && \
    rm -f /tmp/keyring.deb && \
    echo "deb https://deb.debian.org/debian bookworm main" > /etc/apt/sources.list.d/bookworm.list && \
    apt-get update && \
    apt-get install -y --no-install-recommends \
    libopengl0 \
    libxkbcommon0 \
    libxkbcommon-x11-0 \
    libegl1 \
    libdbus-1-3 \
    libstdc++6 \
    && rm -f /etc/apt/sources.list.d/bookworm.list && \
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
