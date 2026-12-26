FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY terrarium ./terrarium
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin terrarium \
 && mkdir /data && chown terrarium /data
USER terrarium
ENV TERRARIUM_HOST=0.0.0.0 TERRARIUM_PORT=8080 TERRARIUM_DATA=/data
EXPOSE 8080
VOLUME /data
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s CMD ["python", "-c", "import urllib.request,sys; urllib.request.urlopen('http://127.0.0.1:8080/healthz', timeout=3)"]
CMD ["python", "-m", "terrarium"]
