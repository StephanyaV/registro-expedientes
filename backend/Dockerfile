FROM python:3.12-slim

# Usuario no-root: si el contenedor es comprometido, limita el impacto.
RUN groupadd -r appgroup && useradd -r -g appgroup appuser

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY scripts ./scripts

RUN chown -R appuser:appgroup /app
USER appuser

EXPOSE 8000

# --proxy-headers: necesario detrás de Nginx. Workers limitados: VPS pequeño.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", \
     "--proxy-headers", "--forwarded-allow-ips=*", "--workers", "2"]
