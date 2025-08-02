"""Raster data processing module using GDAL and rasterio."""

import logging
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Union, Tuple, Any

import numpy as np
import rasterio
from rasterio.mask import mask
from rasterio.warp import calculate_default_transform, reproject, Resampling
from rasterio.windows import Window
from rasterio.merge import merge
from rasterio.plot import show
import geopandas as gpd
from osgeo import gdal, gdalconst

from ..utils.logger import get_logger

logger = get_logger(__name__)

class RasterProcessor:
    """Handles raster data processing operations."""
    
    def __init__(self, temp_dir: Optional[str] = None):
        self.temp_dir = temp_dir or tempfile.gettempdir()
        self.supported_formats = ['.tif', '.tiff', '.vrt', '.img', '.jp2', '.png']
        
        # Configure GDAL
        gdal.UseExceptions()
        
    def load_raster(self, file_path: Union[str, Path]) -> rasterio.DatasetReader:
        """Load raster data.
        
        Args:
            file_path: Path to the raster file
            
        Returns:
            Rasterio dataset reader
        """
        file_path = Path(file_path)
        
        if not file_path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")
            
        if file_path.suffix.lower() not in self.supported_formats:
            raise ValueError(f"Unsupported format: {file_path.suffix}")
            
        try:
            logger.info(f"Loading raster data from {file_path}")
            dataset = rasterio.open(file_path)
            
            logger.info(f"Loaded raster: {dataset.width}x{dataset.height}, "
                       f"{dataset.count} bands, CRS: {dataset.crs}")
            return dataset
            
        except Exception as e:
            logger.error(f"Error loading raster data: {e}")
            raise
    
    def get_raster_info(self, file_path: Union[str, Path]) -> Dict[str, Any]:
        """Get comprehensive raster information.
        
        Args:
            file_path: Path to the raster file
            
        Returns:
            Dictionary with raster metadata
        """
        with self.load_raster(file_path) as dataset:
            info = {
                'path': str(file_path),
                'driver': dataset.driver,
                'width': dataset.width,
                'height': dataset.height,
                'count': dataset.count,
                'crs': str(dataset.crs) if dataset.crs else None,
                'transform': list(dataset.transform),
                'bounds': list(dataset.bounds),
                'nodata': dataset.nodata,
                'dtypes': [dataset.dtypes[i] for i in range(dataset.count)],
                'block_shapes': [dataset.block_shapes[i] for i in range(dataset.count)]
            }
            
            # Get statistics for each band
            stats = []
            for i in range(1, dataset.count + 1):
                band_data = dataset.read(i)
                valid_data = band_data[band_data != dataset.nodata] if dataset.nodata else band_data
                
                if len(valid_data) > 0:
                    band_stats = {
                        'band': i,
                        'min': float(np.min(valid_data)),
                        'max': float(np.max(valid_data)),
                        'mean': float(np.mean(valid_data)),
                        'std': float(np.std(valid_data)),
                        'valid_pixels': len(valid_data),
                        'total_pixels': band_data.size
                    }
                else:
                    band_stats = {
                        'band': i,
                        'min': None,
                        'max': None,
                        'mean': None,
                        'std': None,
                        'valid_pixels': 0,
                        'total_pixels': band_data.size
                    }
                    
                stats.append(band_stats)
                
            info['band_statistics'] = stats
            
        return info
    
    def reproject_raster(self, input_path: Union[str, Path], 
                        output_path: Union[str, Path],
                        target_crs: str,
                        resampling_method: str = 'nearest') -> Dict[str, Any]:
        """Reproject raster to target CRS.
        
        Args:
            input_path: Input raster path
            output_path: Output raster path
            target_crs: Target CRS (e.g., 'EPSG:4326')
            resampling_method: Resampling method
            
        Returns:
            Dictionary with reprojection results
        """
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        resampling_methods = {
            'nearest': Resampling.nearest,
            'bilinear': Resampling.bilinear,
            'cubic': Resampling.cubic,
            'average': Resampling.average
        }
        
        resampling = resampling_methods.get(resampling_method, Resampling.nearest)
        
        try:
            with rasterio.open(input_path) as src:
                if str(src.crs) == target_crs:
                    logger.info(f"Raster already in target CRS: {target_crs}")
                    # Just copy the file
                    with rasterio.open(output_path, 'w', **src.profile) as dst:
                        dst.write(src.read())
                    return {'success': True, 'reprojected': False}
                
                logger.info(f"Reprojecting raster from {src.crs} to {target_crs}")
                
                # Calculate transform and dimensions for target CRS
                transform, width, height = calculate_default_transform(
                    src.crs, target_crs, src.width, src.height, *src.bounds
                )
                
                # Update profile for output
                profile = src.profile.copy()
                profile.update({
                    'crs': target_crs,
                    'transform': transform,
                    'width': width,
                    'height': height
                })
                
                with rasterio.open(output_path, 'w', **profile) as dst:
                    for i in range(1, src.count + 1):
                        reproject(
                            source=rasterio.band(src, i),
                            destination=rasterio.band(dst, i),
                            src_transform=src.transform,
                            src_crs=src.crs,
                            dst_transform=transform,
                            dst_crs=target_crs,
                            resampling=resampling
                        )
                        
            logger.info(f"Successfully reprojected raster to {output_path}")
            return {
                'success': True,
                'reprojected': True,
                'output_path': str(output_path),
                'target_crs': target_crs,
                'resampling_method': resampling_method
            }
            
        except Exception as e:
            logger.error(f"Reprojection failed: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def clip_to_boundary(self, raster_path: Union[str, Path],
                        boundary_path: Union[str, Path],
                        output_path: Union[str, Path],
                        crop: bool = True) -> Dict[str, Any]:
        """Clip raster to vector boundary.
        
        Args:
            raster_path: Input raster path
            boundary_path: Vector boundary path
            output_path: Output clipped raster path
            crop: Whether to crop to boundary extent
            
        Returns:
            Dictionary with clipping results
        """
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        try:
            # Load boundary
            boundary_gdf = gpd.read_file(boundary_path)
            
            with rasterio.open(raster_path) as src:
                # Ensure boundary is in same CRS as raster
                if boundary_gdf.crs != src.crs:
                    logger.info(f"Reprojecting boundary from {boundary_gdf.crs} to {src.crs}")
                    boundary_gdf = boundary_gdf.to_crs(src.crs)
                
                # Get geometries for masking
                geometries = boundary_gdf.geometry.values
                
                logger.info(f"Clipping raster to boundary with {len(geometries)} geometries")
                
                # Perform clipping
                out_image, out_transform = mask(
                    src, geometries, crop=crop, nodata=src.nodata
                )
                
                # Update metadata
                out_meta = src.meta.copy()
                out_meta.update({
                    "driver": "GTiff",
                    "height": out_image.shape[1],
                    "width": out_image.shape[2],
                    "transform": out_transform
                })
                
                # Write clipped raster
                with rasterio.open(output_path, "w", **out_meta) as dest:
                    dest.write(out_image)
                    
            logger.info(f"Successfully clipped raster to {output_path}")
            return {
                'success': True,
                'output_path': str(output_path),
                'original_shape': (src.height, src.width),
                'clipped_shape': (out_image.shape[1], out_image.shape[2])
            }
            
        except Exception as e:
            logger.error(f"Clipping failed: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def resample_raster(self, input_path: Union[str, Path],
                       output_path: Union[str, Path],
                       scale_factor: float = None,
                       target_resolution: Tuple[float, float] = None,
                       resampling_method: str = 'bilinear') -> Dict[str, Any]:
        """Resample raster to different resolution.
        
        Args:
            input_path: Input raster path
            output_path: Output raster path
            scale_factor: Scale factor for resampling (e.g., 0.5 for half resolution)
            target_resolution: Target resolution (x_res, y_res)
            resampling_method: Resampling method
            
        Returns:
            Dictionary with resampling results
        """
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        resampling_methods = {
            'nearest': Resampling.nearest,
            'bilinear': Resampling.bilinear,
            'cubic': Resampling.cubic,
            'average': Resampling.average
        }
        
        resampling = resampling_methods.get(resampling_method, Resampling.bilinear)
        
        try:
            with rasterio.open(input_path) as src:
                if scale_factor:
                    # Calculate new dimensions
                    new_width = int(src.width * scale_factor)
                    new_height = int(src.height * scale_factor)
                    
                    # Calculate new transform
                    transform = src.transform * src.transform.scale(
                        (src.width / new_width),
                        (src.height / new_height)
                    )
                    
                elif target_resolution:
                    x_res, y_res = target_resolution
                    new_width = int((src.bounds.right - src.bounds.left) / x_res)
                    new_height = int((src.bounds.top - src.bounds.bottom) / y_res)
                    
                    transform = rasterio.transform.from_bounds(
                        src.bounds.left, src.bounds.bottom,
                        src.bounds.right, src.bounds.top,
                        new_width, new_height
                    )
                else:
                    raise ValueError("Either scale_factor or target_resolution must be provided")
                
                logger.info(f"Resampling from {src.width}x{src.height} to {new_width}x{new_height}")
                
                # Update profile
                profile = src.profile.copy()
                profile.update({
                    'width': new_width,
                    'height': new_height,
                    'transform': transform
                })
                
                # Resample data
                data = src.read(
                    out_shape=(src.count, new_height, new_width),
                    resampling=resampling
                )
                
                # Write resampled raster
                with rasterio.open(output_path, 'w', **profile) as dst:
                    dst.write(data)
                    
            logger.info(f"Successfully resampled raster to {output_path}")
            return {
                'success': True,
                'output_path': str(output_path),
                'original_shape': (src.height, src.width),
                'new_shape': (new_height, new_width),
                'resampling_method': resampling_method
            }
            
        except Exception as e:
            logger.error(f"Resampling failed: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def calculate_statistics(self, raster_path: Union[str, Path],
                           boundary_path: Optional[Union[str, Path]] = None) -> Dict[str, Any]:
        """Calculate raster statistics.
        
        Args:
            raster_path: Input raster path
            boundary_path: Optional boundary for zonal statistics
            
        Returns:
            Dictionary with statistics
        """
        try:
            with rasterio.open(raster_path) as src:
                stats = {'bands': []}
                
                for i in range(1, src.count + 1):
                    band_data = src.read(i)
                    
                    if boundary_path:
                        # Zonal statistics
                        boundary_gdf = gpd.read_file(boundary_path)
                        if boundary_gdf.crs != src.crs:
                            boundary_gdf = boundary_gdf.to_crs(src.crs)
                        
                        # Mask data to boundary
                        geometries = boundary_gdf.geometry.values
                        masked_data, _ = mask(src, geometries, crop=True, nodata=src.nodata)
                        band_data = masked_data[i-1]
                    
                    # Remove nodata values
                    if src.nodata is not None:
                        valid_data = band_data[band_data != src.nodata]
                    else:
                        valid_data = band_data.flatten()
                    
                    if len(valid_data) > 0:
                        band_stats = {
                            'band': i,
                            'count': len(valid_data),
                            'min': float(np.min(valid_data)),
                            'max': float(np.max(valid_data)),
                            'mean': float(np.mean(valid_data)),
                            'median': float(np.median(valid_data)),
                            'std': float(np.std(valid_data)),
                            'percentiles': {
                                '25': float(np.percentile(valid_data, 25)),
                                '75': float(np.percentile(valid_data, 75)),
                                '95': float(np.percentile(valid_data, 95))
                            }
                        }
                    else:
                        band_stats = {
                            'band': i,
                            'count': 0,
                            'min': None,
                            'max': None,
                            'mean': None,
                            'median': None,
                            'std': None,
                            'percentiles': None
                        }
                    
                    stats['bands'].append(band_stats)
                
                return {
                    'success': True,
                    'statistics': stats,
                    'raster_info': {
                        'width': src.width,
                        'height': src.height,
                        'count': src.count,
                        'crs': str(src.crs),
                        'bounds': list(src.bounds)
                    }
                }
                
        except Exception as e:
            logger.error(f"Statistics calculation failed: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def merge_rasters(self, input_paths: List[Union[str, Path]],
                     output_path: Union[str, Path],
                     method: str = 'first') -> Dict[str, Any]:
        """Merge multiple rasters into one.
        
        Args:
            input_paths: List of input raster paths
            output_path: Output merged raster path
            method: Merge method ('first', 'last', 'min', 'max', 'mean')
            
        Returns:
            Dictionary with merge results
        """
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        try:
            # Open all rasters
            src_files = [rasterio.open(path) for path in input_paths]
            
            logger.info(f"Merging {len(src_files)} rasters using method: {method}")
            
            # Merge rasters
            mosaic, out_trans = merge(src_files, method=method)
            
            # Update metadata
            out_meta = src_files[0].meta.copy()
            out_meta.update({
                "driver": "GTiff",
                "height": mosaic.shape[1],
                "width": mosaic.shape[2],
                "transform": out_trans
            })
            
            # Write merged raster
            with rasterio.open(output_path, "w", **out_meta) as dest:
                dest.write(mosaic)
            
            # Close source files
            for src in src_files:
                src.close()
                
            logger.info(f"Successfully merged rasters to {output_path}")
            return {
                'success': True,
                'output_path': str(output_path),
                'input_count': len(input_paths),
                'method': method,
                'output_shape': (mosaic.shape[1], mosaic.shape[2])
            }
            
        except Exception as e:
            logger.error(f"Merge failed: {e}")
            return {
                'success': False,
                'error': str(e)
            }