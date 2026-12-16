FROM python:3.12-slim
WORKDIR /app
ENV OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY main.py ./
COPY algorithms/ ./algorithms/
USER 10001
EXPOSE 5577
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5577/health')"
CMD ["uvicorn","main:app","--host","0.0.0.0","--port","5577"]
