# Docker is not installed on the build machine. These files are provided for
# reproducibility and have NOT been built or run locally.
# Docker is not installed on the build machine. These files are provided for
# reproducibility and have NOT been built or run locally.
FROM python:3.12-slim
WORKDIR /app
COPY httpd/ ./httpd/
COPY www/ ./www/
RUN useradd -r -u 10001 appuser && chown -R appuser:appuser /app
USER appuser
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8080/')"
CMD ["python", "-m", "httpd", "--host", "0.0.0.0", "--port", "8080", "--root", "www"]
