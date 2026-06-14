# RAGFlow task queue / cache (PRIVATE, volume-backed). Valkey (matches upstream).
# NO default password: REDIS_PASSWORD comes from a Railway generate:true variable.
#
# IMPORTANT: maxmemory-policy is "noeviction" (NOT allkeys-lru). Redis is the
# document task QUEUE here; LRU eviction could silently drop queued parse jobs.
# appendonly persists the queue/cache to the volume across restarts.
FROM valkey/valkey:8

EXPOSE 6379
CMD ["sh", "-c", "valkey-server --requirepass \"$REDIS_PASSWORD\" --maxmemory-policy noeviction --appendonly yes --dir /data"]
