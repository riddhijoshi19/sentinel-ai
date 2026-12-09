FROM python:3.12-slim 

WORKDIR /app

COPY services/payment_service/requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

RUN useradd --create-home appuser

COPY services/payment_service/app.py .
COPY src/sentinel_ai/core/telemetry.py ./telemetry.py

USER appuser

EXPOSE 8000

CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]