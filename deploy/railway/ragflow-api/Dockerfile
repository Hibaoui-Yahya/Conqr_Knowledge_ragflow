# ConqrAI RAGFlow API node (PRIVATE). Web/API + admin; task execution disabled
# (that runs in ragflow-worker).
#
# THIN OVERLAY on the STOCK upstream image — no custom fork build, no GHCR push.
# The only addition is the B2-enabled service_conf.yaml.template (adds the `s3:`
# block so STORAGE_IMPL=AWS_S3 resolves to Backblaze B2). Railway builds this in
# seconds. Local validation ran on stock v0.26.0 and passed all gates; the Gateway
# (not the engine) provides governance, so the stock engine is sufficient.
# Healthcheck uses the stock route /v1/system/healthz (the fork-only
# /v1/health/ready does not exist here).
FROM infiniflow/ragflow:v0.26.0

COPY service_conf.yaml.template /ragflow/conf/service_conf.yaml.template

EXPOSE 9380 9381
# entrypoint.sh is the image ENTRYPOINT; these become its args.
# --enable-adminserver: private provisioning API on 9381 (never public)
# --disable-taskexecutor: API node does not parse/index documents
CMD ["--enable-adminserver", "--disable-taskexecutor"]
