# RishiDrishti API image.
# STATUS: written but NOT built or run in this project's test environment (Docker daemon unavailable
# on the dev machine). Build it once and run `docker run --rm rishidrishti pytest -q` before relying on it.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    RISHIDRISHTI_EPHEMERIS=/app/data/ephemeris/de440s.bsp

WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
COPY migrations ./migrations
RUN pip install --no-cache-dir ".[api]" pytest

# The JPL kernel is public domain but 32 MB: fetch at build time and fail the build on any checksum
# difference (expected value recorded when the kernel was first downloaded for this project).
ARG DE440S_SHA256=C1C7FEEAB882263FC493A9D5A5B2DDD71B54826CDF65D8D17A76126B260A49F2
RUN mkdir -p /app/data/ephemeris \
 && python -c "import urllib.request as u; u.urlretrieve('https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/planets/de440s.bsp', '/app/data/ephemeris/de440s.bsp')" \
 && echo "$(echo ${DE440S_SHA256} | tr 'A-F' 'a-f')  /app/data/ephemeris/de440s.bsp" | sha256sum -c -

COPY tests ./tests
RUN useradd --create-home --uid 10001 app && mkdir -p /app/var && chown -R app /app/var
USER app
EXPOSE 8000
# RISHIDRISHTI_API_KEY and RISHIDRISHTI_DATA_KEY must be supplied at run time (never baked in).
CMD ["python", "-m", "rishidrishti.api.serve"]
