FROM python:3.11-slim AS builder

WORKDIR /build
COPY requirements.txt .
RUN pip install --user --no-cache-dir -r requirements.txt

FROM python:3.11-slim

WORKDIR /app
COPY --from=builder /root/.local /root/.local
COPY . .

RUN chmod +x start.sh

ENV PATH=/root/.local/bin:$PATH
EXPOSE 8000 8501

CMD ["./start.sh"]