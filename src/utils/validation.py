"""Validation utilities for geospatial data processing."""

import re
from pathlib import Path
from typing import Union, List, Optional, Dict, Any

import geopandas as gpd
import rasterio
from shapely.geometry import Point, LineString, Polygon, MultiPoint, MultiLineString, MultiPolygon
from pyproj import CRS
from pyproj.exceptions import CRSError

from .logger import get_logger

logger = get_logger(__name__)

def validate_file_path(file_path: Union[str, Path], 
                      must_exist: bool = True,
                      allowed_extensions: Optional[List[str]] = None) -> bool:
    """Validate file path.
    
    Args:
        file_path: Path to validate
        must_exist: Whether file must exist
        allowed_extensions: List of allowed file extensions
        
    Returns:
        True if valid, raises exception otherwise
    """
    file_path = Path(file_path)
    
    if must_exist and not file_path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")
    
    if allowed_extensions:
        if file_path.suffix.lower() not in [ext.lower() for ext in allowed_extensions]:
            raise ValueError(f"File extension {file_path.suffix} not in allowed extensions: {allowed_extensions}")
    
    return True

def validate_crs(crs: Union[str, int, CRS]) -> bool:
    """Validate coordinate reference system.
    
    Args:
        crs: CRS to validate (EPSG code, proj string, or CRS object)
        
    Returns:
        True if valid, raises exception otherwise
    """
    try:
        if isinstance(crs, str):
            # Handle EPSG codes
            if crs.upper().startswith('EPSG:'):
                epsg_code = int(crs.split(':')[1])
                CRS.from_epsg(epsg_code)
            else:
                # Handle proj strings or other formats
                CRS.from_string(crs)
        elif isinstance(crs, int):
            CRS.from_epsg(crs)
        elif isinstance(crs, CRS):
            # Already a CRS object
            pass
        else:
            raise ValueError(f"Invalid CRS type: {type(crs)}")
            
        return True
        
    except (CRSError, ValueError) as e:
        raise ValueError(f"Invalid CRS: {crs}. Error: {e}")

def validate_geometry(gdf: gpd.GeoDataFrame, 
                     fix_invalid: bool = True) -> gpd.GeoDataFrame:
    """Validate and optionally fix geometries in GeoDataFrame.
    
    Args:
        gdf: GeoDataFrame to validate
        fix_invalid: Whether to attempt fixing invalid geometries
        
    Returns:
        Validated (and optionally fixed) GeoDataFrame
    """
    if gdf.empty:
        logger.warning("Empty GeoDataFrame provided")
        return gdf
    
    # Check for valid geometries
    invalid_mask = ~gdf.geometry.is_valid
    invalid_count = invalid_mask.sum()
    
    if invalid_count > 0:
        logger.warning(f"Found {invalid_count} invalid geometries")
        
        if fix_invalid:
            logger.info("Attempting to fix invalid geometries using buffer(0)")
            gdf.loc[invalid_mask, 'geometry'] = gdf.loc[invalid_mask, 'geometry'].buffer(0)
            
            # Check again after fixing
            still_invalid = ~gdf.geometry.is_valid
            still_invalid_count = still_invalid.sum()
            
            if still_invalid_count > 0:
                logger.warning(f"Could not fix {still_invalid_count} geometries, removing them")
                gdf = gdf[~still_invalid]
            else:
                logger.info("Successfully fixed all invalid geometries")
        else:
            logger.warning("Invalid geometries found but fix_invalid=False")
    
    # Check for empty geometries
    empty_mask = gdf.geometry.is_empty
    empty_count = empty_mask.sum()
    
    if empty_count > 0:
        logger.warning(f"Found {empty_count} empty geometries, removing them")
        gdf = gdf[~empty_mask]
    
    # Check for null geometries
    null_mask = gdf.geometry.isnull()
    null_count = null_mask.sum()
    
    if null_count > 0:
        logger.warning(f"Found {null_count} null geometries, removing them")
        gdf = gdf[~null_mask]
    
    return gdf

def validate_raster_file(file_path: Union[str, Path]) -> Dict[str, Any]:
    """Validate raster file and return metadata.
    
    Args:
        file_path: Path to raster file
        
    Returns:
        Dictionary with validation results and metadata
    """
    file_path = Path(file_path)
    
    try:
        with rasterio.open(file_path) as dataset:
            validation_result = {
                'valid': True,
                'path': str(file_path),
                'driver': dataset.driver,
                'width': dataset.width,
                'height': dataset.height,
                'count': dataset.count,
                'crs': str(dataset.crs) if dataset.crs else None,
                'bounds': list(dataset.bounds),
                'nodata': dataset.nodata,
                'dtypes': [str(dtype) for dtype in dataset.dtypes],
                'issues': []
            }
            
            # Check for common issues
            if dataset.crs is None:
                validation_result['issues'].append('No CRS defined')
            
            if dataset.nodata is None:
                validation_result['issues'].append('No nodata value defined')
            
            # Check if raster has data
            if dataset.width == 0 or dataset.height == 0:
                validation_result['issues'].append('Raster has zero dimensions')
            
            # Check bounds
            bounds = dataset.bounds
            if bounds.left >= bounds.right or bounds.bottom >= bounds.top:
                validation_result['issues'].append('Invalid bounds')
            
            return validation_result
            
    except Exception as e:
        return {
            'valid': False,
            'path': str(file_path),
            'error': str(e),
            'issues': [f'Cannot open raster: {e}']
        }

def validate_vector_file(file_path: Union[str, Path]) -> Dict[str, Any]:
    """Validate vector file and return metadata.
    
    Args:
        file_path: Path to vector file
        
    Returns:
        Dictionary with validation results and metadata
    """
    file_path = Path(file_path)
    
    try:
        gdf = gpd.read_file(file_path)
        
        validation_result = {
            'valid': True,
            'path': str(file_path),
            'feature_count': len(gdf),
            'crs': str(gdf.crs) if gdf.crs else None,
            'bounds': list(gdf.total_bounds) if not gdf.empty else None,
            'geometry_types': list(gdf.geometry.type.unique()),
            'columns': list(gdf.columns),
            'issues': []
        }
        
        # Check for common issues
        if gdf.crs is None:
            validation_result['issues'].append('No CRS defined')
        
        if gdf.empty:
            validation_result['issues'].append('No features found')
        
        # Check geometries
        invalid_geoms = (~gdf.geometry.is_valid).sum()
        if invalid_geoms > 0:
            validation_result['issues'].append(f'{invalid_geoms} invalid geometries')
        
        empty_geoms = gdf.geometry.is_empty.sum()
        if empty_geoms > 0:
            validation_result['issues'].append(f'{empty_geoms} empty geometries')
        
        null_geoms = gdf.geometry.isnull().sum()
        if null_geoms > 0:
            validation_result['issues'].append(f'{null_geoms} null geometries')
        
        return validation_result
        
    except Exception as e:
        return {
            'valid': False,
            'path': str(file_path),
            'error': str(e),
            'issues': [f'Cannot open vector file: {e}']
        }

def validate_processing_parameters(params: Dict[str, Any]) -> Dict[str, Any]:
    """Validate processing parameters.
    
    Args:
        params: Dictionary of processing parameters
        
    Returns:
        Dictionary with validation results
    """
    validation_result = {
        'valid': True,
        'issues': [],
        'warnings': []
    }
    
    # Validate buffer distance
    if 'buffer_distance' in params:
        buffer_dist = params['buffer_distance']
        if not isinstance(buffer_dist, (int, float)) or buffer_dist < 0:
            validation_result['issues'].append('Buffer distance must be a positive number')
            validation_result['valid'] = False
    
    # Validate CRS
    if 'target_crs' in params:
        try:
            validate_crs(params['target_crs'])
        except ValueError as e:
            validation_result['issues'].append(str(e))
            validation_result['valid'] = False
    
    # Validate file paths
    for path_param in ['input_path', 'output_path', 'boundary_path']:
        if path_param in params:
            try:
                # Only check existence for input paths
                must_exist = path_param in ['input_path', 'boundary_path']
                validate_file_path(params[path_param], must_exist=must_exist)
            except (FileNotFoundError, ValueError) as e:
                validation_result['issues'].append(f'{path_param}: {e}')
                validation_result['valid'] = False
    
    # Validate resampling method
    if 'resampling_method' in params:
        valid_methods = ['nearest', 'bilinear', 'cubic', 'average']
        if params['resampling_method'] not in valid_methods:
            validation_result['issues'].append(
                f"Invalid resampling method. Must be one of: {valid_methods}"
            )
            validation_result['valid'] = False
    
    # Validate output format
    if 'output_format' in params:
        valid_formats = ['geojson', 'shapefile', 'gpkg']
        if params['output_format'].lower() not in valid_formats:
            validation_result['issues'].append(
                f"Invalid output format. Must be one of: {valid_formats}"
            )
            validation_result['valid'] = False
    
    return validation_result

def validate_bounds(bounds: List[float]) -> bool:
    """Validate bounding box coordinates.
    
    Args:
        bounds: List of [minx, miny, maxx, maxy]
        
    Returns:
        True if valid, raises exception otherwise
    """
    if len(bounds) != 4:
        raise ValueError("Bounds must contain exactly 4 values: [minx, miny, maxx, maxy]")
    
    minx, miny, maxx, maxy = bounds
    
    if minx >= maxx:
        raise ValueError(f"minx ({minx}) must be less than maxx ({maxx})")
    
    if miny >= maxy:
        raise ValueError(f"miny ({miny}) must be less than maxy ({maxy})")
    
    # Check for reasonable coordinate values (assuming geographic coordinates)
    if abs(minx) > 180 or abs(maxx) > 180:
        logger.warning("X coordinates outside typical geographic range [-180, 180]")
    
    if abs(miny) > 90 or abs(maxy) > 90:
        logger.warning("Y coordinates outside typical geographic range [-90, 90]")
    
    return True