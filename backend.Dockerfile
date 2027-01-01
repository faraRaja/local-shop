# Python backend: accounts, items, cart, orders, checkout, JSON API, fake bank.
FROM python:3.14-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    API_HOST=0.0.0.0 \
    API_PORT=8000 \
    BANK_PORT=8765 \
    BANK_URL=http://localhost:8765 \
    SHOP_DB=/data/users.db

WORKDIR /app
COPY auth.py items.py orders.py checkout.py api.py ./

# Run as a normal user, with /data as the only place it writes.
RUN useradd --system shop && mkdir /data && chown shop /data
USER shop
VOLUME /data

EXPOSE 8000 8765
HEALTHCHECK --interval=5s --timeout=3s --start-period=10s \
  CMD ["python", "-c", "import urllib.request as r; r.urlopen('http://127.0.0.1:8000/api/me', timeout=2)"]

CMD ["python", "api.py"]
