# ConqrAI RAGFlow task-executor node (PRIVATE). Parses/indexes documents from the
# Redis task streams; NO web server. Scale via WS (workers per container); has no
# volume, so Railway replicas are also fine (give each a distinct --host-id).
#
# THIN OVERLAY on the STOCK upstream image (same as ragflow-api) — adds only the
# B2-enabled service_conf.yaml.template. No custom fork build / GHCR push needed.
FROM infiniflow/ragflow:v0.26.0

COPY service_conf.yaml.template /ragflow/conf/service_conf.yaml.template

# --disable-webserver: pure task executor. Worker count comes from WS (env).
CMD ["--disable-webserver"]
