"""Configuration settings for the geospatial processing pipeline."""

import os
from pathlib import Path

# Base paths
BASE_DIR = Path(__file__).parent.parent
DATA_DIR = BASE_DIR / "data"
RAW_DATA_DIR = DATA_DIR / "raw"
PROCESSED_DATA_DIR = DATA_DIR / "processed"
SAMPLE_DATA_DIR = DATA_DIR / "sample"

# Ensure directories exist
for directory in [RAW_DATA_DIR, PROCESSED_DATA_DIR, SAMPLE_DATA_DIR]:
    directory.mkdir(parents=True, exist_ok=True)

# Default CRS settings
DEFAULT_CRS = "EPSG:4326"  # WGS84
EU_CRS = "EPSG:3035"       # ETRS89-extended / LAEA Europe

# Processing settings
PROCESSING_CONFIG = {
    "buffer_distance": 100,  # meters
    "simplify_tolerance": 0.001,
    "max_features": 10000,
    "chunk_size": 1000,
    "temp_dir": "/tmp/geospatial_temp"
}

# Database settings
DATABASE_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "port": os.getenv("DB_PORT", "5432"),
    "database": os.getenv("DB_NAME", ""),
    "username": os.getenv("DB_USER", ""),
    "password": os.getenv("DB_PASSWORD", "")
}

# GeoServer settings
GEOSERVER_CONFIG = {
    "url": os.getenv("GEOSERVER_URL", "http://localhost:8080/geoserver"),
    "username": os.getenv("GEOSERVER_USER", ""),
    "password": os.getenv("GEOSERVER_PASSWORD", ""),
    "workspace": "eu_agriculture",
    "datastore": "postgis_store"
}

# Web service settings
WEB_CONFIG = {
    "host": "0.0.0.0",
    "port": 8000,
    "debug": True,
    "cors_origins": ["*"]
}

# Supported file formats
SUPPORTED_FORMATS = {
    "vector": [".shp", ".geojson", ".gpkg", ".kml", ".gml"],
    "raster": [".tif", ".tiff", ".vrt", ".img", ".jp2", ".png"]
}

# EU sample data URLs
SAMPLE_DATA_URLS = {
    "eu_countries": "https://gisco-services.ec.europa.eu/distribution/v2/countries/geojson/CNTR_RG_60M_2020_4326.geojson",
    "corine_land_cover": "https://land.copernicus.eu/pan-european/corine-land-cover/clc2018",
    "agricultural_parcels": "https://ec.europa.eu/eurostat/web/gisco/geodata/reference-data/administrative-units-statistical-units"
}

# Logging configuration
LOGGING_CONFIG = {
    "level": "INFO",
    "format": "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    "file": BASE_DIR / "logs" / "geospatial.log"
}

# Create logs directory
(BASE_DIR / "logs").mkdir(exist_ok=True)
