"""Vector data processing module using GeoPandas and GDAL."""

import logging
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Union, Any

import geopandas as gpd
import pandas as pd
from shapely.geometry import Point, Polygon, MultiPolygon
from shapely.ops import unary_union
import fiona
from osgeo import ogr, osr

from ..utils.logger import get_logger
from ..utils.validation import validate_geometry, validate_crs

logger = get_logger(__name__)

class VectorProcessor:
    """Handles vector data processing operations."""
    
    def __init__(self, temp_dir: Optional[str] = None):
        self.temp_dir = temp_dir or tempfile.gettempdir()
        self.supported_formats = ['.shp', '.geojson', '.gpkg', '.kml', '.gml']
        
    def load_vector_data(self, file_path: Union[str, Path]) -> gpd.GeoDataFrame:
        """Load vector data from various formats.
        
        Args:
            file_path: Path to the vector file
            
        Returns:
            GeoDataFrame containing the vector data
        """
        file_path = Path(file_path)
        
        if not file_path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")
            
        if file_path.suffix.lower() not in self.supported_formats:
            raise ValueError(f"Unsupported format: {file_path.suffix}")
            
        try:
            logger.info(f"Loading vector data from {file_path}")
            gdf = gpd.read_file(file_path)
            
            # Validate and clean geometry
            gdf = self._clean_geometry(gdf)
            
            logger.info(f"Loaded {len(gdf)} features with CRS: {gdf.crs}")
            return gdf
            
        except Exception as e:
            logger.error(f"Error loading vector data: {e}")
            raise
    
    def reproject(self, gdf: gpd.GeoDataFrame, target_crs: str) -> gpd.GeoDataFrame:
        """Reproject GeoDataFrame to target CRS.
        
        Args:
            gdf: Input GeoDataFrame
            target_crs: Target CRS (e.g., 'EPSG:4326')
            
        Returns:
            Reprojected GeoDataFrame
        """
        if gdf.crs is None:
            logger.warning("No CRS defined, assuming EPSG:4326")
            gdf.crs = "EPSG:4326"
            
        if str(gdf.crs) == target_crs:
            logger.info(f"Data already in target CRS: {target_crs}")
            return gdf
            
        logger.info(f"Reprojecting from {gdf.crs} to {target_crs}")
        return gdf.to_crs(target_crs)
    
    def buffer(self, gdf: gpd.GeoDataFrame, distance: float, 
               resolution: int = 16) -> gpd.GeoDataFrame:
        """Create buffer around geometries.
        
        Args:
            gdf: Input GeoDataFrame
            distance: Buffer distance in CRS units
            resolution: Number of segments per quarter circle
            
        Returns:
            GeoDataFrame with buffered geometries
        """
        logger.info(f"Creating buffer with distance: {distance}")
        
        # Ensure we're in a projected CRS for accurate buffering
        original_crs = gdf.crs
        if gdf.crs and gdf.crs.is_geographic:
            logger.warning("Geographic CRS detected, consider using projected CRS for accurate buffering")
            
        buffered_gdf = gdf.copy()
        buffered_gdf['geometry'] = gdf.geometry.buffer(distance, resolution=resolution)
        
        return buffered_gdf
    
    def clip(self, gdf: gpd.GeoDataFrame, 
             clip_boundary: Union[gpd.GeoDataFrame, Polygon]) -> gpd.GeoDataFrame:
        """Clip GeoDataFrame to boundary.
        
        Args:
            gdf: Input GeoDataFrame to clip
            clip_boundary: Boundary to clip to (GeoDataFrame or Polygon)
            
        Returns:
            Clipped GeoDataFrame
        """
        logger.info("Clipping vector data to boundary")
        
        if isinstance(clip_boundary, gpd.GeoDataFrame):
            # Ensure same CRS
            if clip_boundary.crs != gdf.crs:
                clip_boundary = clip_boundary.to_crs(gdf.crs)
            
            # Union all geometries in clip boundary
            clip_geom = unary_union(clip_boundary.geometry)
        else:
            clip_geom = clip_boundary
            
        # Perform clipping
        clipped = gpd.clip(gdf, clip_geom)
        
        logger.info(f"Clipped from {len(gdf)} to {len(clipped)} features")
        return clipped
    
    def filter_by_attributes(self, gdf: gpd.GeoDataFrame, 
                           filters: Dict[str, Any]) -> gpd.GeoDataFrame:
        """Filter GeoDataFrame by attribute values.
        
        Args:
            gdf: Input GeoDataFrame
            filters: Dictionary of column:value pairs for filtering
            
        Returns:
            Filtered GeoDataFrame
        """
        logger.info(f"Applying attribute filters: {filters}")
        
        filtered_gdf = gdf.copy()
        
        for column, value in filters.items():
            if column not in filtered_gdf.columns:
                logger.warning(f"Column '{column}' not found in data")
                continue
                
            if isinstance(value, list):
                filtered_gdf = filtered_gdf[filtered_gdf[column].isin(value)]
            elif isinstance(value, dict) and 'min' in value and 'max' in value:
                filtered_gdf = filtered_gdf[
                    (filtered_gdf[column] >= value['min']) & 
                    (filtered_gdf[column] <= value['max'])
                ]
            else:
                filtered_gdf = filtered_gdf[filtered_gdf[column] == value]
                
        logger.info(f"Filtered from {len(gdf)} to {len(filtered_gdf)} features")
        return filtered_gdf
    
    def simplify(self, gdf: gpd.GeoDataFrame, tolerance: float) -> gpd.GeoDataFrame:
        """Simplify geometries using Douglas-Peucker algorithm.
        
        Args:
            gdf: Input GeoDataFrame
            tolerance: Simplification tolerance
            
        Returns:
            GeoDataFrame with simplified geometries
        """
        logger.info(f"Simplifying geometries with tolerance: {tolerance}")
        
        simplified_gdf = gdf.copy()
        simplified_gdf['geometry'] = gdf.geometry.simplify(tolerance, preserve_topology=True)
        
        return simplified_gdf
    
    def export(self, gdf: gpd.GeoDataFrame, output_path: Union[str, Path], 
               format_type: str = 'geojson', **kwargs) -> Dict[str, Any]:
        """Export GeoDataFrame to various formats.
        
        Args:
            gdf: GeoDataFrame to export
            output_path: Output file path
            format_type: Output format ('geojson', 'shapefile', 'gpkg')
            **kwargs: Additional parameters for export
            
        Returns:
            Dictionary with export results
        """
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        logger.info(f"Exporting {len(gdf)} features to {output_path} as {format_type}")
        
        try:
            if format_type.lower() == 'geojson':
                gdf.to_file(output_path, driver='GeoJSON', **kwargs)
            elif format_type.lower() == 'shapefile':
                gdf.to_file(output_path, driver='ESRI Shapefile', **kwargs)
            elif format_type.lower() == 'gpkg':
                gdf.to_file(output_path, driver='GPKG', **kwargs)
            else:
                raise ValueError(f"Unsupported export format: {format_type}")
                
            result = {
                'success': True,
                'output_path': str(output_path),
                'format': format_type,
                'feature_count': len(gdf),
                'crs': str(gdf.crs),
                'bounds': gdf.total_bounds.tolist()
            }
            
            logger.info(f"Successfully exported to {output_path}")
            return result
            
        except Exception as e:
            logger.error(f"Export failed: {e}")
            return {
                'success': False,
                'error': str(e),
                'output_path': str(output_path)
            }
    
    def process_file(self, input_path: Union[str, Path], 
                    output_path: Optional[Union[str, Path]] = None,
                    operations: Optional[List[Dict]] = None,
                    target_crs: Optional[str] = None,
                    output_format: str = 'geojson') -> Dict[str, Any]:
        """Process vector file with multiple operations.
        
        Args:
            input_path: Input file path
            output_path: Output file path (optional)
            operations: List of operations to perform
            target_crs: Target CRS for reprojection
            output_format: Output format
            
        Returns:
            Dictionary with processing results
        """
        try:
            # Load data
            gdf = self.load_vector_data(input_path)
            
            # Apply operations
            if operations:
                for operation in operations:
                    op_type = operation.get('type')
                    params = operation.get('params', {})
                    
                    if op_type == 'buffer':
                        gdf = self.buffer(gdf, **params)
                    elif op_type == 'clip':
                        clip_data = self.load_vector_data(params['boundary_path'])
                        gdf = self.clip(gdf, clip_data)
                    elif op_type == 'filter':
                        gdf = self.filter_by_attributes(gdf, params)
                    elif op_type == 'simplify':
                        gdf = self.simplify(gdf, **params)
                        
            # Reproject if needed
            if target_crs:
                gdf = self.reproject(gdf, target_crs)
                
            # Export if output path provided
            if output_path:
                return self.export(gdf, output_path, output_format)
            else:
                return {
                    'success': True,
                    'data': gdf,
                    'feature_count': len(gdf),
                    'crs': str(gdf.crs)
                }
                
        except Exception as e:
            logger.error(f"Processing failed: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def _clean_geometry(self, gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
        """Clean and validate geometries."""
        # Remove invalid geometries
        valid_mask = gdf.geometry.is_valid
        if not valid_mask.all():
            logger.warning(f"Found {(~valid_mask).sum()} invalid geometries, attempting to fix")
            gdf.loc[~valid_mask, 'geometry'] = gdf.loc[~valid_mask, 'geometry'].buffer(0)
            
        # Remove empty geometries
        non_empty_mask = ~gdf.geometry.is_empty
        if not non_empty_mask.all():
            logger.warning(f"Removing {(~non_empty_mask).sum()} empty geometries")
            gdf = gdf[non_empty_mask]
            
        return gdf