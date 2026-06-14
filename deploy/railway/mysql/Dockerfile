# RAGFlow metadata DB (PRIVATE, volume-backed). Authoritative for tenants, KBs,
# users, API keys, document records. NO default MYSQL_ROOT_PASSWORD baked in:
# it comes from a Railway generate:true variable at runtime.
FROM mysql:8.0.39

COPY init.sql /docker-entrypoint-initdb.d/
EXPOSE 3306

# Match RAGFlow's expected server settings (from the upstream compose).
CMD ["--max_connections=1000", \
     "--character-set-server=utf8mb4", \
     "--collation-server=utf8mb4_unicode_ci", \
     "--default-authentication-plugin=mysql_native_password", \
     "--binlog_expire_logs_seconds=604800"]
