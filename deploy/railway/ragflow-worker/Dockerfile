# ConqrAI RAGFlow task-executor node (PRIVATE). Parses/indexes documents from the
# Redis task streams; NO web server. Scale via the WS env var (workers per
# container). Has no volume, so Railway replicas are also possible — give each
# replica a distinct --host-id (see RAILWAY_PRODUCTION_DEPLOYMENT.md).
#
# REQUIRED: replace the tag with YOUR pushed ConqrAI fork image (same image as
# ragflow-api).
FROM ghcr.io/conqrai/conqrai-ragflow:v0.26.0

# --disable-webserver: pure task executor. Worker count comes from WS (env).
CMD ["--disable-webserver"]
