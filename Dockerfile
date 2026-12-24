FROM python:3.13-slim AS base

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ ./src/
# HOME/MPLCONFIGDIR: the 'nobody' user has no real home directory, so point
# anything that wants to write cache/config files at /tmp (fixes matplotlib
# cache warnings and gunicorn control-server errors on boot).
ENV PYTHONPATH=/app/src \
    MOP_DATABASE_PATH=/app/data/mop_tracker.db \
    MOP_USERS_DATABASE_PATH=/app/data/users.db \
    HOME=/tmp \
    MPLCONFIGDIR=/tmp/matplotlib

RUN mkdir -p /app/data && chown -R nobody:nogroup /app/data
USER nobody

EXPOSE 8000
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "--workers", "2", "mop_tracker:create_app()"]
