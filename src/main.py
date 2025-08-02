"""Main entry point for the geospatial processing pipeline."""

import argparse
import sys
from pathlib import Path
from typing import Dict, List, Optional, Any

# Add project root to path for imports
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.processors.vector_processor import VectorProcessor
from src.processors.raster_processor import RasterProcessor
from src.services.geoserver_service import GeoServerService
from src.utils.data_downloader import DataDownloader
from src.utils.logger import setup_logging, get_logger
from src.utils.validation import validate_processing_parameters

# Import settings
from config.settings import (
    LOGGING_CONFIG, GEOSERVER_CONFIG, SAMPLE_DATA_DIR, 
    PROCESSED_DATA_DIR, DEFAULT_CRS, EU_CRS
)

# Setup logging
setup_logging(
    log_level=LOGGING_CONFIG["level"],
    log_file=LOGGING_CONFIG["file"],
    log_format=LOGGING_CONFIG["format"]
)

logger = get_logger(__name__)

class GeospatialPipeline:
    """Main geospatial processing pipeline."""
    
    def __init__(self):
        self.vector_processor = VectorProcessor()
        self.raster_processor = RasterProcessor()
        self.data_downloader = DataDownloader()
        
        # Initialize GeoServer service if available
        try:
            self.geoserver_service = GeoServerService(
                GEOSERVER_CONFIG["url"],
                GEOSERVER_CONFIG["username"],
                GEOSERVER_CONFIG["password"]
            )
            logger.info("GeoServer service initialized")
        except Exception as e:
            logger.warning(f"GeoServer not available: {e}")
            self.geoserver_service = None
    
    def setup_sample_data(self) -> Dict[str, Any]:
        """Download and setup sample data.
        
        Returns:
            Dictionary with setup results
        """
        logger.info("Setting up sample data...")
        
        results = {
            'downloaded_datasets': {},
            'dummy_data': {},
            'errors': []
        }
        
        try:
            # Download sample datasets
            download_results = self.data_downloader.download_all_sample_data()
            results['downloaded_datasets'] = download_results
            
            # Create dummy agricultural data
            dummy_results = self.data_downloader.create_dummy_agricultural_data()
            results['dummy_data'] = dummy_results
            
            logger.info("Sample data setup completed")
            
        except Exception as e:
            error_msg = f"Error setting up sample data: {e}"
            logger.error(error_msg)
            results['errors'].append(error_msg)
        
        return results
    
    def demonstrate_vector_processing(self) -> Dict[str, Any]:
        """Demonstrate vector processing capabilities.
        
        Returns:
            Dictionary with processing results
        """
        logger.info("Demonstrating vector processing...")
        
        results = {
            'operations': [],
            'errors': []
        }
        
        try:
            # Use EU countries data for demonstration
            countries_file = SAMPLE_DATA_DIR / "eu_countries.geojson"
            fields_file = SAMPLE_DATA_DIR / "eu_agricultural_fields.geojson"
            
            if not countries_file.exists():
                logger.warning(f"Countries file not found: {countries_file}")
                return results
            
            # 1. Load and reproject EU countries
            logger.info("1. Loading and reprojecting EU countries data")
            countries_gdf = self.vector_processor.load_vector_data(countries_file)
            countries_eu_crs = self.vector_processor.reproject(countries_gdf, EU_CRS)
            
            # Export reprojected data
            countries_output = PROCESSED_DATA_DIR / "eu_countries_laea.geojson"
            reproject_result = self.vector_processor.export(
                countries_eu_crs, countries_output, 'geojson'
            )
            results['operations'].append({
                'operation': 'reproject_countries',
                'result': reproject_result
            })
            
            # 2. Create buffer around countries
            logger.info("2. Creating 50km buffer around countries")
            countries_buffered = self.vector_processor.buffer(
                countries_eu_crs, distance=50000  # 50km in meters
            )
            
            buffer_output = PROCESSED_DATA_DIR / "eu_countries_buffer_50km.geojson"
            buffer_result = self.vector_processor.export(
                countries_buffered, buffer_output, 'geojson'
            )
            results['operations'].append({
                'operation': 'buffer_countries',
                'result': buffer_result
            })
            
            # 3. Filter countries by area (if area column exists)
            if 'AREA_KM2' in countries_gdf.columns:
                logger.info("3. Filtering large countries (>100,000 km²)")
                large_countries = self.vector_processor.filter_by_attributes(
                    countries_gdf, {'AREA_KM2': {'min': 100000, 'max': float('inf')}}
                )
                
                large_countries_output = PROCESSED_DATA_DIR / "eu_large_countries.geojson"
                filter_result = self.vector_processor.export(
                    large_countries, large_countries_output, 'geojson'
                )
                results['operations'].append({
                    'operation': 'filter_large_countries',
                    'result': filter_result
                })
            
            # 4. Process agricultural fields if available
            if fields_file.exists():
                logger.info("4. Processing agricultural fields")
                
                # Load fields
                fields_gdf = self.vector_processor.load_vector_data(fields_file)
                
                # Filter fields by country
                german_fields = self.vector_processor.filter_by_attributes(
                    fields_gdf, {'country': 'DE'}
                )
                
                if len(german_fields) > 0:
                    # Reproject to EU CRS
                    german_fields_eu = self.vector_processor.reproject(german_fields, EU_CRS)
                    
                    # Create 100m buffer around fields
                    german_fields_buffered = self.vector_processor.buffer(
                        german_fields_eu, distance=100  # 100m
                    )
                    
                    fields_output = PROCESSED_DATA_DIR / "german_fields_buffered.geojson"
                    fields_result = self.vector_processor.export(
                        german_fields_buffered, fields_output, 'geojson'
                    )
                    results['operations'].append({
                        'operation': 'process_german_fields',
                        'result': fields_result
                    })
            
            logger.info("Vector processing demonstration completed")
            
        except Exception as e:
            error_msg = f"Error in vector processing demonstration: {e}"
            logger.error(error_msg)
            results['errors'].append(error_msg)
        
        return results
    
    def demonstrate_geoserver_publishing(self) -> Dict[str, Any]:
        """Demonstrate GeoServer publishing capabilities.
        
        Returns:
            Dictionary with publishing results
        """
        logger.info("Demonstrating GeoServer publishing...")
        
        results = {
            'operations': [],
            'errors': []
        }
        
        if not self.geoserver_service:
            error_msg = "GeoServer service not available"
            logger.warning(error_msg)
            results['errors'].append(error_msg)
            return results
        
        try:
            workspace_name = GEOSERVER_CONFIG["workspace"]
            
            # 1. Create workspace
            logger.info(f"1. Creating workspace: {workspace_name}")
            workspace_result = self.geoserver_service.create_workspace(workspace_name)
            results['operations'].append({
                'operation': 'create_workspace',
                'result': workspace_result
            })
            
            # 2. Create datastore
            logger.info("2. Creating datastore")
            datastore_result = self.geoserver_service.create_datastore(
                workspace=workspace_name,
                datastore_name="vector_data",
                datastore_type="shapefile",
                connection_params={'url': f'file:{PROCESSED_DATA_DIR}/'}
            )
            results['operations'].append({
                'operation': 'create_datastore',
                'result': datastore_result
            })
            
            # 3. Convert GeoJSON to Shapefile for GeoServer
            geojson_files = list(PROCESSED_DATA_DIR.glob("*.geojson"))
            
            for geojson_file in geojson_files[:2]:  # Limit to first 2 files
                logger.info(f"3. Converting and publishing: {geojson_file.name}")
                
                # Convert to shapefile
                gdf = self.vector_processor.load_vector_data(geojson_file)
                shapefile_path = PROCESSED_DATA_DIR / f"{geojson_file.stem}.shp"
                
                export_result = self.vector_processor.export(
                    gdf, shapefile_path, 'shapefile'
                )
                
                if export_result['success']:
                    # Upload to GeoServer
                    upload_result = self.geoserver_service.upload_shapefile(
                        workspace=workspace_name,
                        datastore="vector_data",
                        shapefile_path=shapefile_path,
                        layer_name=geojson_file.stem
                    )
                    
                    results['operations'].append({
                        'operation': f'publish_{geojson_file.stem}',
                        'result': upload_result
                    })
                    
                    # Generate Leaflet code
                    if upload_result['success']:
                        leaflet_wms = self.geoserver_service.generate_leaflet_code(
                            workspace_name, geojson_file.stem, 'wms'
                        )
                        leaflet_wfs = self.geoserver_service.generate_leaflet_code(
                            workspace_name, geojson_file.stem, 'wfs'
                        )
                        
                        # Save Leaflet code to file
                        leaflet_file = PROCESSED_DATA_DIR / f"{geojson_file.stem}_leaflet.js"
                        with open(leaflet_file, 'w') as f:
                            f.write(f"// WMS Layer\n{leaflet_wms}\n\n")
                            f.write(f"// WFS Layer\n{leaflet_wfs}\n")
                        
                        logger.info(f"Leaflet code saved to: {leaflet_file}")
            
            logger.info("GeoServer publishing demonstration completed")
            
        except Exception as e:
            error_msg = f"Error in GeoServer publishing demonstration: {e}"
            logger.error(error_msg)
            results['errors'].append(error_msg)
        
        return results
    
    def run_complete_pipeline(self) -> Dict[str, Any]:
        """Run the complete geospatial processing pipeline.
        
        Returns:
            Dictionary with complete pipeline results
        """
        logger.info("Starting complete geospatial processing pipeline...")
        
        pipeline_results = {
            'setup_data': {},
            'vector_processing': {},
            'geoserver_publishing': {},
            'summary': {},
            'errors': []
        }
        
        try:
            # 1. Setup sample data
            pipeline_results['setup_data'] = self.setup_sample_data()
            
            # 2. Demonstrate vector processing
            pipeline_results['vector_processing'] = self.demonstrate_vector_processing()
            
            # 3. Demonstrate GeoServer publishing
            pipeline_results['geoserver_publishing'] = self.demonstrate_geoserver_publishing()
            
            # 4. Generate summary
            total_operations = (
                len(pipeline_results['vector_processing'].get('operations', [])) +
                len(pipeline_results['geoserver_publishing'].get('operations', []))
            )
            
            total_errors = (
                len(pipeline_results['setup_data'].get('errors', [])) +
                len(pipeline_results['vector_processing'].get('errors', [])) +
                len(pipeline_results['geoserver_publishing'].get('errors', []))
            )
            
            pipeline_results['summary'] = {
                'total_operations': total_operations,
                'total_errors': total_errors,
                'success_rate': (total_operations - total_errors) / max(total_operations, 1) * 100,
                'processed_data_dir': str(PROCESSED_DATA_DIR),
                'sample_data_dir': str(SAMPLE_DATA_DIR)
            }
            
            logger.info(f"Pipeline completed with {total_operations} operations and {total_errors} errors")
            
        except Exception as e:
            error_msg = f"Error in complete pipeline: {e}"
            logger.error(error_msg)
            pipeline_results['errors'].append(error_msg)
        
        return pipeline_results
    
    def list_available_operations(self) -> Dict[str, List[str]]:
        """List all available operations.
        
        Returns:
            Dictionary with available operations by category
        """
        return {
            'vector_operations': [
                'load_vector_data',
                'reproject',
                'buffer',
                'clip',
                'filter_by_attributes',
                'simplify',
                'export'
            ],
            'raster_operations': [
                'load_raster',
                'get_raster_info',
                'reproject_raster',
                'clip_to_boundary',
                'resample_raster',
                'calculate_statistics',
                'merge_rasters'
            ],
            'geoserver_operations': [
                'create_workspace',
                'create_datastore',
                'upload_shapefile',
                'publish_layer',
                'list_workspaces',
                'list_layers',
                'delete_layer'
            ],
            'data_operations': [
                'download_sample_data',
                'create_dummy_agricultural_data',
                'list_available_datasets'
            ]
        }

def main():
    """Main function with command line interface."""
    parser = argparse.ArgumentParser(
        description="Geospatial Data Processing Pipeline",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python src/main.py --setup-data
  python src/main.py --run-pipeline
  python src/main.py --vector-demo
  python src/main.py --geoserver-demo
  python src/main.py --list-operations
        """
    )
    
    parser.add_argument(
        '--setup-data',
        action='store_true',
        help='Download and setup sample data'
    )
    
    parser.add_argument(
        '--run-pipeline',
        action='store_true',
        help='Run the complete processing pipeline'
    )
    
    parser.add_argument(
        '--vector-demo',
        action='store_true',
        help='Run vector processing demonstration'
    )
    
    parser.add_argument(
        '--geoserver-demo',
        action='store_true',
        help='Run GeoServer publishing demonstration'
    )
    
    parser.add_argument(
        '--list-operations',
        action='store_true',
        help='List all available operations'
    )
    
    parser.add_argument(
        '--output-format',
        choices=['json', 'summary'],
        default='summary',
        help='Output format for results'
    )
    
    args = parser.parse_args()
    
    # Initialize pipeline
    pipeline = GeospatialPipeline()
    
    # Execute requested operation
    if args.setup_data:
        results = pipeline.setup_sample_data()
        print("\n=== Sample Data Setup ===")
        if args.output_format == 'json':
            import json
            print(json.dumps(results, indent=2))
        else:
            print(f"Downloaded datasets: {len(results.get('downloaded_datasets', {}).get('results', {}))}")
            print(f"Dummy data created: {results.get('dummy_data', {}).get('success', False)}")
            print(f"Errors: {len(results.get('errors', []))}")
    
    elif args.vector_demo:
        results = pipeline.demonstrate_vector_processing()
        print("\n=== Vector Processing Demo ===")
        if args.output_format == 'json':
            import json
            print(json.dumps(results, indent=2))
        else:
            print(f"Operations completed: {len(results.get('operations', []))}")
            print(f"Errors: {len(results.get('errors', []))}")
            for op in results.get('operations', []):
                print(f"  - {op['operation']}: {op['result'].get('success', False)}")
    
    elif args.geoserver_demo:
        results = pipeline.demonstrate_geoserver_publishing()
        print("\n=== GeoServer Publishing Demo ===")
        if args.output_format == 'json':
            import json
            print(json.dumps(results, indent=2))
        else:
            print(f"Operations completed: {len(results.get('operations', []))}")
            print(f"Errors: {len(results.get('errors', []))}")
            for op in results.get('operations', []):
                print(f"  - {op['operation']}: {op['result'].get('success', False)}")
    
    elif args.run_pipeline:
        results = pipeline.run_complete_pipeline()
        print("\n=== Complete Pipeline Results ===")
        if args.output_format == 'json':
            import json
            print(json.dumps(results, indent=2))
        else:
            summary = results.get('summary', {})
            print(f"Total operations: {summary.get('total_operations', 0)}")
            print(f"Total errors: {summary.get('total_errors', 0)}")
            print(f"Success rate: {summary.get('success_rate', 0):.1f}%")
            print(f"Processed data directory: {summary.get('processed_data_dir', 'N/A')}")
    
    elif args.list_operations:
        operations = pipeline.list_available_operations()
        print("\n=== Available Operations ===")
        for category, ops in operations.items():
            print(f"\n{category.replace('_', ' ').title()}:")
            for op in ops:
                print(f"  - {op}")
    
    else:
        parser.print_help()
        print("\nTo get started, try:")
        print("  python src/main.py --setup-data")
        print("  python src/main.py --run-pipeline")

if __name__ == "__main__":
    main()