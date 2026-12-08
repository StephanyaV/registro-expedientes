-- =============================================================================
-- Migración 004: índices de rendimiento para expedientes y audit_log
-- Fecha: 2026-12-01
-- Idempotente: usa CREATE INDEX IF NOT EXISTS
-- =============================================================================

-- 1. Ordenamiento por creado_en DESC en listado principal
CREATE INDEX IF NOT EXISTS ix_expedientes_creado_en
    ON expedientes (creado_en DESC);

-- 2. Índice compuesto para consultas mensuales con carry-over (estatus + fecha)
CREATE INDEX IF NOT EXISTS ix_expedientes_estatus_fecha
    ON expedientes (estatus, fecha);

-- 3. Índice en audit_log para consultas rápidas de bloqueo multi-worker por intentos fallidos
CREATE INDEX IF NOT EXISTS ix_audit_log_accion_detalle_fecha
    ON audit_log (accion, detalle, creado_en DESC);

-- 4. (Opcional) Búsquedas rápidas con ILIKE '%texto%' vía trigramas (requiere extensión pg_trgm):
-- CREATE EXTENSION IF NOT EXISTS pg_trgm;
-- CREATE INDEX IF NOT EXISTS ix_expedientes_numero_trgm ON expedientes USING gin (numero_expediente gin_trgm_ops);
-- CREATE INDEX IF NOT EXISTS ix_expedientes_asunto_trgm ON expedientes USING gin (asunto gin_trgm_ops);
-- CREATE INDEX IF NOT EXISTS ix_expedientes_carpeta_trgm ON expedientes USING gin (carpeta gin_trgm_ops);
