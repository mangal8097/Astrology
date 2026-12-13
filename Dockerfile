# RishiDrishti API image.
#
# Verified (Docker 29.5, linux/amd64): builds; the test suite passes inside the `test` target; the
# `runtime` target starts, enforces the API key, serves requests and keeps data across restarts.
# NOT verified: other architectures, other base-image versions, any orchestrator (Kubernetes etc.).
#
#   docker build -t rishidrishti .                      # runtime image (no tests, no pytest)
#   docker build --target test -t rishidrishti:test .   # image that also contains the test suite
#   docker run --rm rishidrishti:test                   # runs the tests (default command of that target)
#
# Secrets (RISHIDRISHTI_API_KEY, RISHIDRISHTI_DATA_KEY) are supplied at run time, never baked in.
FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    RISHIDRISHTI_EPHEMERIS=/app/data/ephemeris/de440s.bsp
WORKDIR /app

# A real (non-editable) install, so the container runs the same code path as a pip-installed
# deployment. Runtime data (seed rules, migrations, UI) ships inside the package; see pyproject.toml.
COPY pyproject.toml ./
COPY src ./src
RUN pip install --no-cache-dir ".[api]"

# The JPL kernel is public domain but 32 MB: fetch at build time and fail the build on any checksum
# difference (expected value recorded when the kernel was first downloaded for this project).
ARG DE440S_SHA256=C1C7FEEAB882263FC493A9D5A5B2DDD71B54826CDF65D8D17A76126B260A49F2
RUN mkdir -p /app/data/ephemeris \
 && python -c "import urllib.request as u; u.urlretrieve('https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/planets/de440s.bsp', '/app/data/ephemeris/de440s.bsp')" \
 && echo "$(echo ${DE440S_SHA256} | tr 'A-F' 'a-f')  /app/data/ephemeris/de440s.bsp" | sha256sum -c -


FROM base AS test
# The tests import from the installed package (not ./src): remove the source copy so a missing
# package-data file cannot be masked by the source tree being on the path.
RUN rm -rf /app/src
COPY tests ./tests
RUN pip install --no-cache-dir pytest
CMD ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider", "-o", "pythonpath="]


FROM base AS runtime
RUN rm -rf /app/src \
 && useradd --create-home --uid 10001 app && mkdir -p /app/var && chown -R app /app/var
USER app
EXPOSE 8000
CMD ["python", "-m", "rishidrishti.api.serve"]
