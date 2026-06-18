-- SedAlert-AB · Inicialización de extensiones PostgreSQL
-- Se ejecuta automáticamente al crear el contenedor por primera vez.

-- TimescaleDB (series temporales de sensores IoT)
CREATE EXTENSION IF NOT EXISTS timescaledb CASCADE;

-- PostGIS (capas geográficas, cuenca, HRUs)
CREATE EXTENSION IF NOT EXISTS postgis CASCADE;
CREATE EXTENSION IF NOT EXISTS postgis_topology CASCADE;

-- UUIDs para claves primarias
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Búsqueda de texto en español (alertas, logs)
CREATE EXTENSION IF NOT EXISTS pg_trgm;
