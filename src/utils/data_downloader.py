"""Data downloader for sample EU agricultural and geospatial datasets."""

import requests
import zipfile
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Union, Any
from urllib.parse import urlparse
import json

import geopandas as gpd
import pandas as pd
from shapely.geometry import Point, Polygon
import numpy as np

from .logger import get_logger
from config.settings import SAMPLE_DATA_DIR, RAW_DATA_DIR

logger = get_logger(__name__)

class DataDownloader:
    """Downloads and manages sample geospatial datasets."""
    
    def __init__(self, data_dir: Optional[Path] = None):
        self.data_dir = data_dir or SAMPLE_DATA_DIR
        self.data_dir.mkdir(parents=True, exist_ok=True)
        
        # Sample data sources
        self.data_sources = {
            "eu_countries": {
                "url": "https://gisco-services.ec.europa.eu/distribution/v2/countries/geojson/CNTR_RG_60M_2020_4326.geojson",
                "description": "EU Countries boundaries (60M scale)",
                "format": "geojson",
                "filename": "eu_countries.geojson"
            },
            "eu_nuts_regions": {
                "url": "https://gisco-services.ec.europa.eu/distribution/v2/nuts/geojson/NUTS_RG_60M_2021_4326.geojson",
                "description": "EU NUTS regions (60M scale)",
                "format": "geojson",
                "filename": "eu_nuts_regions.geojson"
            },
            "natural_earth_countries": {
                "url": "https://www.naturalearthdata.com/http//www.naturalearthdata.com/download/110m/cultural/ne_110m_admin_0_countries.zip",
                "description": "Natural Earth Countries (110m)",
                "format": "shapefile",
                "filename": "ne_110m_admin_0_countries.shp"
            }
        }
    
    def download_file(self, url: str, output_path: Path, 
                     chunk_size: int = 8192) -> bool:
        """Download a file from URL.
        
        Args:
            url: URL to download from
            output_path: Local path to save file
            chunk_size: Download chunk size in bytes
            
        Returns:
            True if successful, False otherwise
        """
        try:
            logger.info(f"Downloading {url} to {output_path}")
            
            response = requests.get(url, stream=True)
            response.raise_for_status()
            
            output_path.parent.mkdir(parents=True, exist_ok=True)
            
            with open(output_path, 'wb') as f:
                for chunk in response.iter_content(chunk_size=chunk_size):
                    if chunk:
                        f.write(chunk)
            
            logger.info(f"Successfully downloaded {output_path}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to download {url}: {e}")
            return False
    
    def extract_zip(self, zip_path: Path, extract_dir: Path) -> List[Path]:
        """Extract ZIP file and return list of extracted files.
        
        Args:
            zip_path: Path to ZIP file
            extract_dir: Directory to extract to
            
        Returns:
            List of extracted file paths
        """
        extracted_files = []
        
        try:
            with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                zip_ref.extractall(extract_dir)
                extracted_files = [extract_dir / name for name in zip_ref.namelist()]
            
            logger.info(f"Extracted {len(extracted_files)} files from {zip_path}")
            return extracted_files
            
        except Exception as e:
            logger.error(f"Failed to extract {zip_path}: {e}")
            return []
    
    def download_sample_data(self, dataset_name: str) -> Dict[str, Any]:
        """Download a specific sample dataset.
        
        Args:
            dataset_name: Name of the dataset to download
            
        Returns:
            Dictionary with download results
        """
        if dataset_name not in self.data_sources:
            return {
                'success': False,
                'error': f"Unknown dataset: {dataset_name}",
                'available_datasets': list(self.data_sources.keys())
            }
        
        dataset_info = self.data_sources[dataset_name]
        url = dataset_info['url']
        filename = dataset_info['filename']
        output_path = self.data_dir / filename
        
        # Check if file already exists
        if output_path.exists():
            logger.info(f"Dataset {dataset_name} already exists at {output_path}")
            return {
                'success': True,
                'dataset_name': dataset_name,
                'file_path': str(output_path),
                'already_exists': True,
                'description': dataset_info['description']
            }
        
        # Download file
        if url.endswith('.zip'):
            # Download ZIP file to temporary location
            with tempfile.NamedTemporaryFile(suffix='.zip', delete=False) as temp_file:
                temp_path = Path(temp_file.name)
            
            if self.download_file(url, temp_path):
                # Extract ZIP file
                extracted_files = self.extract_zip(temp_path, self.data_dir)
                
                # Find the main shapefile
                shp_files = [f for f in extracted_files if f.suffix == '.shp']
                if shp_files:
                    main_file = shp_files[0]
                    # Rename to expected filename if needed
                    if main_file.name != filename:
                        new_path = self.data_dir / filename
                        main_file.rename(new_path)
                        output_path = new_path
                    else:
                        output_path = main_file
                
                # Clean up temp file
                temp_path.unlink(missing_ok=True)
                
                return {
                    'success': True,
                    'dataset_name': dataset_name,
                    'file_path': str(output_path),
                    'extracted_files': [str(f) for f in extracted_files],
                    'description': dataset_info['description']
                }
            else:
                return {
                    'success': False,
                    'error': f"Failed to download {url}"
                }
        else:
            # Direct file download
            if self.download_file(url, output_path):
                return {
                    'success': True,
                    'dataset_name': dataset_name,
                    'file_path': str(output_path),
                    'description': dataset_info['description']
                }
            else:
                return {
                    'success': False,
                    'error': f"Failed to download {url}"
                }
    
    def download_all_sample_data(self) -> Dict[str, Any]:
        """Download all available sample datasets.
        
        Returns:
            Dictionary with download results for all datasets
        """
        results = {}
        
        for dataset_name in self.data_sources.keys():
            logger.info(f"Downloading dataset: {dataset_name}")
            results[dataset_name] = self.download_sample_data(dataset_name)
        
        # Summary
        successful = sum(1 for r in results.values() if r['success'])
        total = len(results)
        
        return {
            'summary': {
                'total_datasets': total,
                'successful_downloads': successful,
                'failed_downloads': total - successful
            },
            'results': results
        }
    
    def create_dummy_agricultural_data(self) -> Dict[str, Any]:
        """Create dummy EU agricultural field and crop data.
        
        Returns:
            Dictionary with created dummy data information
        """
        try:
            # Create dummy field boundaries
            fields_data = self._create_dummy_fields()
            fields_path = self.data_dir / "eu_agricultural_fields.geojson"
            fields_data.to_file(fields_path, driver='GeoJSON')
            
            # Create dummy crop data
            crops_data = self._create_dummy_crops()
            crops_path = self.data_dir / "eu_crop_types.geojson"
            crops_data.to_file(crops_path, driver='GeoJSON')
            
            # Create dummy farm boundaries
            farms_data = self._create_dummy_farms()
            farms_path = self.data_dir / "eu_farm_boundaries.geojson"
            farms_data.to_file(farms_path, driver='GeoJSON')
            
            logger.info("Successfully created dummy agricultural data")
            
            return {
                'success': True,
                'files_created': {
                    'fields': str(fields_path),
                    'crops': str(crops_path),
                    'farms': str(farms_path)
                },
                'feature_counts': {
                    'fields': len(fields_data),
                    'crops': len(crops_data),
                    'farms': len(farms_data)
                }
            }
            
        except Exception as e:
            logger.error(f"Failed to create dummy agricultural data: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def _create_dummy_fields(self, num_fields: int = 100) -> gpd.GeoDataFrame:
        """Create dummy agricultural field polygons."""
        np.random.seed(42)  # For reproducible results
        
        # Focus on EU agricultural regions (approximate bounding box)
        min_lon, max_lon = -10, 30
        min_lat, max_lat = 35, 70
        
        fields = []
        
        for i in range(num_fields):
            # Random center point
            center_lon = np.random.uniform(min_lon, max_lon)
            center_lat = np.random.uniform(min_lat, max_lat)
            
            # Random field size (in degrees, roughly 100m to 2km)
            field_size = np.random.uniform(0.001, 0.02)
            
            # Create rectangular field with some variation
            width = field_size * np.random.uniform(0.5, 2.0)
            height = field_size * np.random.uniform(0.5, 2.0)
            
            # Add some rotation
            angle = np.random.uniform(0, 2 * np.pi)
            
            # Create field polygon
            corners = [
                (-width/2, -height/2),
                (width/2, -height/2),
                (width/2, height/2),
                (-width/2, height/2)
            ]
            
            # Rotate corners
            rotated_corners = []
            for x, y in corners:
                new_x = x * np.cos(angle) - y * np.sin(angle)
                new_y = x * np.sin(angle) + y * np.cos(angle)
                rotated_corners.append((center_lon + new_x, center_lat + new_y))
            
            field_polygon = Polygon(rotated_corners)
            
            # Field attributes
            field_data = {
                'field_id': f"FIELD_{i+1:04d}",
                'area_ha': np.random.uniform(1, 50),
                'soil_type': np.random.choice(['clay', 'loam', 'sand', 'silt']),
                'slope': np.random.uniform(0, 15),
                'elevation': np.random.uniform(0, 500),
                'irrigation': np.random.choice([True, False], p=[0.3, 0.7]),
                'organic': np.random.choice([True, False], p=[0.2, 0.8]),
                'country': np.random.choice(['DE', 'FR', 'IT', 'ES', 'PL', 'NL', 'BE']),
                'geometry': field_polygon
            }
            
            fields.append(field_data)
        
        return gpd.GeoDataFrame(fields, crs='EPSG:4326')
    
    def _create_dummy_crops(self, num_crops: int = 150) -> gpd.GeoDataFrame:
        """Create dummy crop type data."""
        np.random.seed(43)
        
        # EU crop types
        crop_types = [
            'wheat', 'barley', 'corn', 'oats', 'rye',
            'potatoes', 'sugar_beet', 'sunflower', 'rapeseed',
            'soybeans', 'tomatoes', 'onions', 'carrots',
            'apples', 'grapes', 'olives', 'pasture', 'fallow'
        ]
        
        min_lon, max_lon = -10, 30
        min_lat, max_lat = 35, 70
        
        crops = []
        
        for i in range(num_crops):
            # Random location
            lon = np.random.uniform(min_lon, max_lon)
            lat = np.random.uniform(min_lat, max_lat)
            
            # Create crop area (smaller than fields)
            area_size = np.random.uniform(0.0005, 0.01)
            
            # Create polygon
            num_points = np.random.randint(4, 8)
            angles = np.linspace(0, 2*np.pi, num_points, endpoint=False)
            
            points = []
            for angle in angles:
                radius = area_size * np.random.uniform(0.5, 1.0)
                x = lon + radius * np.cos(angle)
                y = lat + radius * np.sin(angle)
                points.append((x, y))
            
            crop_polygon = Polygon(points)
            
            # Crop attributes
            crop_type = np.random.choice(crop_types)
            
            crop_data = {
                'crop_id': f"CROP_{i+1:04d}",
                'crop_type': crop_type,
                'variety': f"{crop_type}_var_{np.random.randint(1, 5)}",
                'planting_date': f"2023-{np.random.randint(3, 6):02d}-{np.random.randint(1, 28):02d}",
                'harvest_date': f"2023-{np.random.randint(8, 11):02d}-{np.random.randint(1, 28):02d}",
                'yield_tons_ha': np.random.uniform(2, 15),
                'fertilizer_kg_ha': np.random.uniform(50, 300),
                'pesticide_applications': np.random.randint(0, 5),
                'irrigation_mm': np.random.uniform(0, 500),
                'country': np.random.choice(['DE', 'FR', 'IT', 'ES', 'PL', 'NL', 'BE']),
                'geometry': crop_polygon
            }
            
            crops.append(crop_data)
        
        return gpd.GeoDataFrame(crops, crs='EPSG:4326')
    
    def _create_dummy_farms(self, num_farms: int = 50) -> gpd.GeoDataFrame:
        """Create dummy farm boundary data."""
        np.random.seed(44)
        
        min_lon, max_lon = -10, 30
        min_lat, max_lat = 35, 70
        
        farms = []
        
        for i in range(num_farms):
            # Random center
            center_lon = np.random.uniform(min_lon, max_lon)
            center_lat = np.random.uniform(min_lat, max_lat)
            
            # Farm size (larger than fields)
            farm_size = np.random.uniform(0.01, 0.1)
            
            # Create irregular farm boundary
            num_points = np.random.randint(6, 12)
            angles = np.linspace(0, 2*np.pi, num_points, endpoint=False)
            
            points = []
            for angle in angles:
                radius = farm_size * np.random.uniform(0.3, 1.0)
                x = center_lon + radius * np.cos(angle)
                y = center_lat + radius * np.sin(angle)
                points.append((x, y))
            
            farm_polygon = Polygon(points)
            
            # Farm attributes
            farm_data = {
                'farm_id': f"FARM_{i+1:04d}",
                'farm_name': f"Farm {i+1}",
                'owner': f"Farmer {i+1}",
                'total_area_ha': np.random.uniform(10, 500),
                'farm_type': np.random.choice(['crop', 'livestock', 'mixed', 'organic']),
                'established_year': np.random.randint(1950, 2020),
                'employees': np.random.randint(1, 20),
                'annual_revenue': np.random.uniform(50000, 2000000),
                'certification': np.random.choice(['organic', 'conventional', 'sustainable'], p=[0.2, 0.6, 0.2]),
                'country': np.random.choice(['DE', 'FR', 'IT', 'ES', 'PL', 'NL', 'BE']),
                'geometry': farm_polygon
            }
            
            farms.append(farm_data)
        
        return gpd.GeoDataFrame(farms, crs='EPSG:4326')
    
    def list_available_datasets(self) -> Dict[str, Any]:
        """List all available datasets for download.
        
        Returns:
            Dictionary with dataset information
        """
        return {
            'sample_datasets': self.data_sources,
            'dummy_datasets': {
                'eu_agricultural_fields': 'Dummy agricultural field boundaries',
                'eu_crop_types': 'Dummy crop type data',
                'eu_farm_boundaries': 'Dummy farm boundary data'
            }
        }
    
    def get_dataset_info(self, dataset_name: str) -> Dict[str, Any]:
        """Get information about a specific dataset.
        
        Args:
            dataset_name: Name of the dataset
            
        Returns:
            Dictionary with dataset information
        """
        if dataset_name in self.data_sources:
            info = self.data_sources[dataset_name].copy()
            file_path = self.data_dir / info['filename']
            info['local_path'] = str(file_path)
            info['exists'] = file_path.exists()
            
            if info['exists']:
                try:
                    if info['format'] in ['geojson', 'shapefile']:
                        gdf = gpd.read_file(file_path)
                        info['feature_count'] = len(gdf)
                        info['crs'] = str(gdf.crs)
                        info['bounds'] = gdf.total_bounds.tolist()
                        info['columns'] = list(gdf.columns)
                except Exception as e:
                    info['error'] = f"Could not read file: {e}"
            
            return info
        else:
            return {
                'error': f"Dataset '{dataset_name}' not found",
                'available_datasets': list(self.data_sources.keys())
            }