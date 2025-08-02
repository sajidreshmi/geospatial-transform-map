"""Tests for vector processor module."""

import pytest
import geopandas as gpd
from shapely.geometry import Point, Polygon
import tempfile
import os
from pathlib import Path

# Add src to path for imports
import sys
sys.path.insert(0, str(Path(__file__).parent.parent / 'src'))

from processors.vector_processor import VectorProcessor


class TestVectorProcessor:
    """Test cases for VectorProcessor class."""
    
    @pytest.fixture
    def processor(self):
        """Create a VectorProcessor instance for testing."""
        return VectorProcessor()
    
    @pytest.fixture
    def sample_gdf(self):
        """Create a sample GeoDataFrame for testing."""
        points = [Point(0, 0), Point(1, 1), Point(2, 2)]
        gdf = gpd.GeoDataFrame(
            {'id': [1, 2, 3], 'name': ['A', 'B', 'C']},
            geometry=points,
            crs='EPSG:4326'
        )
        return gdf
    
    @pytest.fixture
    def sample_polygon_gdf(self):
        """Create a sample polygon GeoDataFrame for testing."""
        polygon = Polygon([(0, 0), (2, 0), (2, 2), (0, 2), (0, 0)])
        gdf = gpd.GeoDataFrame(
            {'id': [1], 'area': [4.0]},
            geometry=[polygon],
            crs='EPSG:4326'
        )
        return gdf
    
    def test_reproject(self, processor, sample_gdf):
        """Test reprojection functionality."""
        # Reproject to Web Mercator
        reprojected = processor.reproject(sample_gdf, 'EPSG:3857')
        
        assert reprojected.crs.to_string() == 'EPSG:3857'
        assert len(reprojected) == len(sample_gdf)
        assert list(reprojected.columns) == list(sample_gdf.columns)
    
    def test_buffer(self, processor, sample_gdf):
        """Test buffer functionality."""
        # Project to a metric CRS first for accurate buffering
        projected = processor.reproject(sample_gdf, 'EPSG:3857')
        buffered = processor.buffer(projected, distance=1000)
        
        assert len(buffered) == len(projected)
        # Check that geometries are now polygons
        assert all(geom.geom_type == 'Polygon' for geom in buffered.geometry)
    
    def test_clip(self, processor, sample_gdf, sample_polygon_gdf):
        """Test clipping functionality."""
        clipped = processor.clip(sample_gdf, sample_polygon_gdf)
        
        # Should have fewer or equal features
        assert len(clipped) <= len(sample_gdf)
        assert clipped.crs == sample_gdf.crs
    
    def test_filter_by_attributes(self, processor, sample_gdf):
        """Test attribute filtering."""
        # Filter by ID
        filtered = processor.filter_by_attributes(
            sample_gdf, 
            {'id': {'min': 2, 'max': 3}}
        )
        
        assert len(filtered) == 2
        assert list(filtered['id']) == [2, 3]
    
    def test_simplify(self, processor, sample_polygon_gdf):
        """Test geometry simplification."""
        simplified = processor.simplify(sample_polygon_gdf, tolerance=0.1)
        
        assert len(simplified) == len(sample_polygon_gdf)
        assert simplified.crs == sample_polygon_gdf.crs
    
    def test_export_geojson(self, processor, sample_gdf):
        """Test exporting to GeoJSON."""
        with tempfile.NamedTemporaryFile(suffix='.geojson', delete=False) as tmp:
            output_path = tmp.name
        
        try:
            result = processor.export(sample_gdf, output_path)
            
            assert result['success'] is True
            assert os.path.exists(output_path)
            
            # Read back and verify
            loaded = gpd.read_file(output_path)
            assert len(loaded) == len(sample_gdf)
            
        finally:
            if os.path.exists(output_path):
                os.unlink(output_path)
    
    def test_process_file_chain(self, processor, sample_gdf):
        """Test chaining multiple operations."""
        with tempfile.NamedTemporaryFile(suffix='.geojson', delete=False) as input_tmp:
            input_path = input_tmp.name
        
        with tempfile.NamedTemporaryFile(suffix='.geojson', delete=False) as output_tmp:
            output_path = output_tmp.name
        
        try:
            # Save sample data
            sample_gdf.to_file(input_path, driver='GeoJSON')
            
            # Process with multiple operations
            result = processor.process_file(
                input_file=input_path,
                output_file=output_path,
                operations=[
                    {'operation': 'reproject', 'target_crs': 'EPSG:3857'},
                    {'operation': 'buffer', 'distance': 1000}
                ]
            )
            
            assert result['success'] is True
            assert os.path.exists(output_path)
            
            # Verify result
            processed = gpd.read_file(output_path)
            assert len(processed) == len(sample_gdf)
            assert processed.crs.to_string() == 'EPSG:3857'
            
        finally:
            for path in [input_path, output_path]:
                if os.path.exists(path):
                    os.unlink(path)
    
    def test_invalid_operation(self, processor, sample_gdf):
        """Test handling of invalid operations."""
        with tempfile.NamedTemporaryFile(suffix='.geojson', delete=False) as input_tmp:
            input_path = input_tmp.name
        
        with tempfile.NamedTemporaryFile(suffix='.geojson', delete=False) as output_tmp:
            output_path = output_tmp.name
        
        try:
            # Save sample data
            sample_gdf.to_file(input_path, driver='GeoJSON')
            
            # Try invalid operation
            result = processor.process_file(
                input_file=input_path,
                output_file=output_path,
                operations=[
                    {'operation': 'invalid_operation'}
                ]
            )
            
            assert result['success'] is False
            assert 'error' in result
            
        finally:
            for path in [input_path, output_path]:
                if os.path.exists(path):
                    os.unlink(path)


if __name__ == '__main__':
    pytest.main([__file__])