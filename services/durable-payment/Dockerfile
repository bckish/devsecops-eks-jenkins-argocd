FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --disable-pip-version-check --no-cache-dir -r requirements.txt && mkdir /state && chown 10001:10001 /state
COPY service.py .
USER 10001:10001
EXPOSE 8080
ENTRYPOINT ["python", "service.py"]
CMD ["serve"]
