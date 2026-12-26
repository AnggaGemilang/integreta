FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY scripts ./scripts
COPY sql ./sql
COPY content ./content

# Test ikut ke image karena di sinilah satu-satunya tempat dependensinya
# lengkap - tidak ada venv di mesin pengembang. Tanpa ini suite-nya tidak bisa
# dijalankan sama sekali, dan refactor apa pun kehilangan jaring pengamannya.
# pytest sendiri sudah ikut lewat requirements.txt.
COPY pytest.ini .
COPY tests ./tests

CMD ["python", "-m", "app.adapter.worker.worker"]
