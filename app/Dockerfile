# Image unique du coffre de documents Portelune (API).
# Image de base officielle « slim » (Debian 13), épinglée par DIGEST : elle ne peut pas changer sous nos pieds.
ARG PYTHON_IMAGE=python:3.12.16-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

# --- Étape 1 : dépendances (jetée après le build) ---
FROM ${PYTHON_IMAGE} AS build
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN python -m venv /opt/venv
COPY requirements.txt /tmp/requirements.txt
RUN /opt/venv/bin/pip install -r /tmp/requirements.txt \
 && /opt/venv/bin/pip uninstall -y pip

# --- Étape 2 : image finale, uniquement ce qui sert à l'exécution ---
FROM ${PYTHON_IMAGE}
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
RUN pip uninstall -y pip \
 && useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin coffre
COPY --from=build /opt/venv /opt/venv
WORKDIR /app
# Seul le code de l'application : ni tests, ni documentation. Fichiers propriété de root (lecture seule).
COPY coffre/ ./coffre/
USER 10001
EXPOSE 8000
CMD ["uvicorn", "coffre.api:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
