FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
COPY apps/api/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd -m app
# schema.sql sits two levels above apps/api (the migration reads it from there)
COPY schema.sql /srv/schema.sql
COPY apps/api /srv/apps/api
WORKDIR /srv/apps/api
USER app
EXPOSE 8000
CMD ["gunicorn", "config.wsgi:application", "-c", "gunicorn.conf.py"]
