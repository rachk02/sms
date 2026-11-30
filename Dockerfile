# Image de l'application : service web et workers, selon la commande lancée.
FROM python:3.14-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH" \
    DJANGO_SETTINGS_MODULE=config.settings.prod

# Résolveur DNS borné (décision A10) : getaddrinfo n'a pas de délai en Python,
# et l'échéance d'une livraison de webhook ne couvre pas la résolution du nom.
# La glibc lit RES_OPTIONS au lancement du processus et l'ajoute aux options de
# resolv.conf, que le moteur de conteneurs réécrit : deux secondes par essai,
# deux essais. Vaut pour le service web et pour les workers, quel que soit
# l'orchestrateur qui lance l'image.
ENV RES_OPTIONS="timeout:2 attempts:2"

WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY . .

RUN useradd --system --uid 10001 --home-dir /app sms && chown -R sms /app
USER sms

EXPOSE 8000
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3"]
