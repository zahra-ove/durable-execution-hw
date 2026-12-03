FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 LAB_DATA=/data
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY main.py model.py desk.py settings.py fault.py verify.py ./
COPY flows ./flows
ENTRYPOINT ["python", "main.py"]
CMD ["demo"]
