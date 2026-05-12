FROM python:3.11-slim

WORKDIR /app

# Install Python deps first so they cache across code changes
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py .

# Cloud Run injects PORT; Gradio binds to it in app.py
ENV PORT=8080
EXPOSE 8080

CMD ["python", "app.py"]
