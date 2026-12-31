FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py reports.py history.py finance.py prices.py facility.py pdftext.py users.py recycle.py availability.py desk.py deskwords.py timing.py ./
COPY fonts ./fonts
COPY static ./static
RUN useradd -r -u 1500 shone && mkdir -p /data && chown shone /data
USER shone
EXPOSE 8000
HEALTHCHECK CMD python -c "import urllib.request;urllib.request.urlopen('http://localhost:8000/health')"
CMD ["gunicorn", "-w", "1", "--threads", "16", "-b", "0.0.0.0:8000", "--access-logfile", "-", "app:app"]
