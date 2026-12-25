FROM python:3.13-slim
WORKDIR /app
COPY . .
ENV SANKALAN_DATA=/data/sankalan.db PYTHONUNBUFFERED=1
CMD ["python", "run.py", "--host", "0.0.0.0"]
