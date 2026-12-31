FROM python:3.12-slim
RUN pip install --no-cache-dir "pynetdicom>=2.1,<4" "pydicom>=2.4,<4"
COPY check_radiology.py /check_radiology.py
ENTRYPOINT ["python", "/check_radiology.py"]
