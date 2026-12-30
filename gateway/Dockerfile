# One-shot job that writes the Kong configuration into a shared volume.
FROM python:3.12-slim
WORKDIR /srv
RUN pip install --no-cache-dir "PyJWT[crypto]==2.10.1"
COPY render.py kong.template.yml ./
CMD ["python", "render.py"]
