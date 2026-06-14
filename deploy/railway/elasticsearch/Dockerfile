# Elasticsearch index (PRIVATE, volume-backed). Single node.
# NO default ELASTIC_PASSWORD baked in — it is supplied at runtime via Railway's
# generate:true variable (see deploy/railway/railway.json).
FROM elasticsearch:8.11.3

ENV discovery.type=single-node
ENV xpack.security.enabled=true
ENV xpack.security.http.ssl.enabled=false
ENV xpack.security.transport.ssl.enabled=false
ENV bootstrap.memory_lock=false
# Heap: keep <= 50% of the service's RAM allocation. Raise to 4g+ for production
# corpora. 2g is a safe floor; 1g risks OOM under real ingestion.
ENV ES_JAVA_OPTS="-Xms2g -Xmx2g"
# Stay out of read-only flood stage if the volume fills.
ENV cluster.routing.allocation.disk.watermark.low=2gb
ENV cluster.routing.allocation.disk.watermark.high=1gb
ENV cluster.routing.allocation.disk.watermark.flood_stage=512mb

EXPOSE 9200
