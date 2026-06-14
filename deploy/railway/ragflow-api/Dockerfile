# ConqrAI RAGFlow API node (PRIVATE). Web/API + admin; task execution disabled
# (that runs in ragflow-worker). Thin overlay over the pushed ConqrAI fork image.
#
# REQUIRED: replace the tag below with YOUR pushed fork image. The fork — not the
# stock infiniflow image — is mandatory: it adds /v1/health/ready and the
# production secret-refusal enforcement this deployment relies on.
FROM ghcr.io/conqrai/conqrai-ragflow:v0.26.0

EXPOSE 9380 9381
# entrypoint.sh is the image ENTRYPOINT; these become its args.
# --enable-adminserver: private provisioning API on 9381 (never public)
# --disable-taskexecutor: API node does not parse/index documents
CMD ["--enable-adminserver", "--disable-taskexecutor"]
