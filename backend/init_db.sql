-- Se ejecuta una sola vez al crear el volumen de Postgres.
-- Refuerza el principio de menor privilegio: el usuario de la app NO es
-- superusuario y solo puede operar sobre su propio esquema.

REVOKE ALL ON DATABASE expedientes FROM PUBLIC;
GRANT CONNECT ON DATABASE expedientes TO expedientes_app;
GRANT USAGE, CREATE ON SCHEMA public TO expedientes_app;

-- Las tablas se crean vía Alembic/SQLAlchemy; una vez creadas, considera
-- ejecutar además:
--   ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE
--   ON TABLES TO expedientes_app;
