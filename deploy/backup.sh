#!/bin/sh
# Sauvegarde quotidienne : base PostgreSQL + fichiers chiffrés et clés. Rétention : 30 jours.
set -e
while true; do
  stamp=$(date +%Y-%m-%d)
  pg_dump -h db -U docpme docpme | gzip > "/backups/db-$stamp.sql.gz"
  tar -czf "/backups/files-$stamp.tar.gz" -C /data .
  find /backups -type f -mtime +30 -delete
  echo "Sauvegarde $stamp terminée"
  sleep 86400
done
