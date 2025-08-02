#!/usr/bin/env python3
"""
Complete Workflow Example for EU Geospatial Data Processing Platform

This script demonstrates the complete workflow of the geospatial processing pipeline:
1. Data download and setup
2. Vector data processing (reprojection, buffering, clipping, filtering)
3. Raster data processing (if available)
4. GeoServer publishing
5. Web service integration
6. Export and visualization

Usage:
    python examples/complete_workflow_example.py
"""

import sys
import json
from pathlib import Path
from datetime import datetime

# Add src to Python path
project_root = Path(__file__).parent.parent
src_path = project_root / "src"
sys.path.insert(0, str(src_path))
sys.path.insert(0, str(project_root))

# Import our modules
from processors.vector_processor import VectorProcessor
from processors.raster_processor import RasterProcessor
from services.geoserver_service import GeoServerService
from utils.data_downloader import DataDownloader
from utils.logger import setup_logging, get_logger
from utils.validation import validate_processing_parameters
from config.settings import (
    SAMPLE_DATA_DIR, PROCESSED_DATA_DIR, DEFAULT_CRS, EU_CRS,
    GEOSERVER_CONFIG, LOGGING_CONFIG
)

# Setup logging
setup_logging(
    log_level=LOGGING_CONFIG["level"],
    log_file=LOGGING_CONFIG["file"],
    log_format=LOGGING_CONFIG["format"]
)

logger = get_logger(__name__)

class WorkflowExample:
    """Complete workflow example demonstrating all platform capabilities."""
    
    def __init__(self):
        """Initialize processors and services."""
        self.vector_processor = VectorProcessor()
        self.raster_processor = RasterProcessor()
        self.data_downloader = DataDownloader()
        
        # Initialize GeoServer service (optional)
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
        
        self.results = {
            'workflow_start': datetime.now().isoformat(),
            'steps': [],
            'outputs': [],
            'errors': []
        }
    
    def log_step(self, step_name, description, success=True, details=None):
        """Log a workflow step."""
        step = {
            'step': step_name,
            'description': description,
            'timestamp': datetime.now().isoformat(),
            'success': success,
            'details': details or {}
        }
        self.results['steps'].append(step)
        
        status = "✅" if success else "❌"
        logger.info(f"{status} {step_name}: {description}")
        print(f"{status} {step_name}: {description}")
    
    def step_1_data_setup(self):
        """Step 1: Download and setup sample data."""
        print("\n" + "="*60)
        print("STEP 1: DATA SETUP")
        print("="*60)
        
        try:
            # Download sample datasets
            print("📥 Downloading sample datasets...")
            download_results = self.data_downloader.download_all_sample_data()
            
            self.log_step(
                "download_sample_data",
                "Downloaded EU sample datasets",
                success=download_results.get('success', False),
                details=download_results
            )
            
            # Create dummy agricultural data
            print("🌾 Creating dummy agricultural data...")
            dummy_results = self.data_downloader.create_dummy_agricultural_data()
            
            self.log_step(
                "create_dummy_data",
                "Created dummy EU agricultural data",
                success=dummy_results.get('success', False),
                details=dummy_results
            )
            
            # List available datasets
            available_datasets = self.data_downloader.list_available_datasets()
            print(f"📊 Available datasets: {len(available_datasets)}")
            for dataset in available_datasets:
                print(f"   - {dataset['name']}: {dataset['description']}")
            
            return True
            
        except Exception as e:
            self.log_step("data_setup", f"Failed: {e}", success=False)
            return False
    
    def step_2_vector_processing(self):
        """Step 2: Comprehensive vector data processing."""
        print("\n" + "="*60)
        print("STEP 2: VECTOR DATA PROCESSING")
        print("="*60)
        
        try:
            # 2.1: Load and inspect EU countries
            countries_file = SAMPLE_DATA_DIR / "eu_countries.geojson"
            if not countries_file.exists():
                self.log_step("load_countries", "EU countries file not found", success=False)
                return False
            
            print("🗺️  Loading EU countries data...")
            countries_gdf = self.vector_processor.load_vector_data(countries_file)
            
            self.log_step(
                "load_countries",
                f"Loaded {len(countries_gdf)} EU countries",
                details={'features': len(countries_gdf), 'crs': str(countries_gdf.crs)}
            )
            
            # 2.2: Reproject to EU-specific CRS
            print(f"🔄 Reprojecting to EU CRS ({EU_CRS})...")
            countries_eu = self.vector_processor.reproject(countries_gdf, EU_CRS)
            
            # Export reprojected data
            countries_eu_file = PROCESSED_DATA_DIR / "eu_countries_laea.geojson"
            export_result = self.vector_processor.export(countries_eu, countries_eu_file, 'geojson')
            
            self.log_step(
                "reproject_countries",
                f"Reprojected countries to {EU_CRS}",
                success=export_result['success'],
                details=export_result
            )
            
            if export_result['success']:
                self.results['outputs'].append(str(countries_eu_file))
            
            # 2.3: Create buffers around countries
            print("🔵 Creating 50km buffer around countries...")
            countries_buffered = self.vector_processor.buffer(countries_eu, distance=50000)
            
            buffer_file = PROCESSED_DATA_DIR / "eu_countries_buffer_50km.geojson"
            buffer_result = self.vector_processor.export(countries_buffered, buffer_file, 'geojson')
            
            self.log_step(
                "buffer_countries",
                "Created 50km buffer around countries",
                success=buffer_result['success'],
                details=buffer_result
            )
            
            if buffer_result['success']:
                self.results['outputs'].append(str(buffer_file))
            
            # 2.4: Filter large countries (if area data available)
            if 'AREA_KM2' in countries_gdf.columns:
                print("🔍 Filtering large countries (>100,000 km²)...")
                large_countries = self.vector_processor.filter_by_attributes(
                    countries_gdf, {'AREA_KM2': {'min': 100000, 'max': float('inf')}}
                )
                
                large_countries_file = PROCESSED_DATA_DIR / "eu_large_countries.geojson"
                filter_result = self.vector_processor.export(large_countries, large_countries_file, 'geojson')
                
                self.log_step(
                    "filter_large_countries",
                    f"Filtered {len(large_countries)} large countries",
                    success=filter_result['success'],
                    details=filter_result
                )
                
                if filter_result['success']:
                    self.results['outputs'].append(str(large_countries_file))
            
            # 2.5: Process agricultural fields
            fields_file = SAMPLE_DATA_DIR / "eu_agricultural_fields.geojson"
            if fields_file.exists():
                print("🌾 Processing agricultural fields...")
                
                fields_gdf = self.vector_processor.load_vector_data(fields_file)
                
                # Filter German fields
                german_fields = self.vector_processor.filter_by_attributes(
                    fields_gdf, {'country': 'DE'}
                )
                
                if len(german_fields) > 0:
                    # Reproject and buffer
                    german_fields_eu = self.vector_processor.reproject(german_fields, EU_CRS)
                    german_fields_buffered = self.vector_processor.buffer(german_fields_eu, distance=100)
                    
                    german_fields_file = PROCESSED_DATA_DIR / "german_fields_buffered.geojson"
                    fields_result = self.vector_processor.export(
                        german_fields_buffered, german_fields_file, 'geojson'
                    )
                    
                    self.log_step(
                        "process_german_fields",
                        f"Processed {len(german_fields)} German agricultural fields",
                        success=fields_result['success'],
                        details=fields_result
                    )
                    
                    if fields_result['success']:
                        self.results['outputs'].append(str(german_fields_file))
            
            # 2.6: Demonstrate clipping operation
            if len(countries_eu) > 0 and fields_file.exists():
                print("✂️  Demonstrating clipping operation...")
                
                # Get Germany boundary
                germany = countries_eu[countries_eu['NAME'].str.contains('Germany', case=False, na=False)]
                
                if len(germany) > 0:
                    # Clip fields to Germany
                    fields_in_germany = self.vector_processor.clip(fields_gdf, germany.iloc[0:1])
                    
                    clipped_file = PROCESSED_DATA_DIR / "fields_clipped_to_germany.geojson"
                    clip_result = self.vector_processor.export(fields_in_germany, clipped_file, 'geojson')
                    
                    self.log_step(
                        "clip_fields_to_germany",
                        f"Clipped {len(fields_in_germany)} fields to Germany boundary",
                        success=clip_result['success'],
                        details=clip_result
                    )
                    
                    if clip_result['success']:
                        self.results['outputs'].append(str(clipped_file))
            
            return True
            
        except Exception as e:
            self.log_step("vector_processing", f"Failed: {e}", success=False)
            return False
    
    def step_3_geoserver_publishing(self):
        """Step 3: Publish data to GeoServer."""
        print("\n" + "="*60)
        print("STEP 3: GEOSERVER PUBLISHING")
        print("="*60)
        
        if not self.geoserver_service:
            self.log_step("geoserver_check", "GeoServer service not available", success=False)
            return False
        
        try:
            workspace_name = GEOSERVER_CONFIG["workspace"]
            
            # 3.1: Create workspace
            print(f"🏗️  Creating workspace: {workspace_name}...")
            workspace_result = self.geoserver_service.create_workspace(workspace_name)
            
            self.log_step(
                "create_workspace",
                f"Created workspace: {workspace_name}",
                success=workspace_result['success'],
                details=workspace_result
            )
            
            # 3.2: Create datastore
            print("📦 Creating datastore...")
            datastore_result = self.geoserver_service.create_datastore(
                workspace=workspace_name,
                datastore_name="vector_data",
                datastore_type="shapefile",
                connection_params={'url': f'file:{PROCESSED_DATA_DIR}/'}
            )
            
            self.log_step(
                "create_datastore",
                "Created shapefile datastore",
                success=datastore_result['success'],
                details=datastore_result
            )
            
            # 3.3: Convert and publish layers
            geojson_files = list(PROCESSED_DATA_DIR.glob("*.geojson"))
            published_layers = []
            
            for geojson_file in geojson_files[:3]:  # Limit to first 3 files
                print(f"📤 Publishing: {geojson_file.name}...")
                
                # Convert to shapefile
                gdf = self.vector_processor.load_vector_data(geojson_file)
                shapefile_path = PROCESSED_DATA_DIR / f"{geojson_file.stem}.shp"
                
                export_result = self.vector_processor.export(gdf, shapefile_path, 'shapefile')
                
                if export_result['success']:
                    # Upload to GeoServer
                    upload_result = self.geoserver_service.upload_shapefile(
                        workspace=workspace_name,
                        datastore="vector_data",
                        shapefile_path=shapefile_path,
                        layer_name=geojson_file.stem
                    )
                    
                    self.log_step(
                        f"publish_{geojson_file.stem}",
                        f"Published layer: {geojson_file.stem}",
                        success=upload_result['success'],
                        details=upload_result
                    )
                    
                    if upload_result['success']:
                        published_layers.append(geojson_file.stem)
                        
                        # Generate Leaflet code
                        leaflet_wms = self.geoserver_service.generate_leaflet_code(
                            workspace_name, geojson_file.stem, 'wms'
                        )
                        leaflet_wfs = self.geoserver_service.generate_leaflet_code(
                            workspace_name, geojson_file.stem, 'wfs'
                        )
                        
                        # Save Leaflet code
                        leaflet_file = PROCESSED_DATA_DIR / f"{geojson_file.stem}_leaflet.js"
                        with open(leaflet_file, 'w') as f:
                            f.write(f"// WMS Layer for {geojson_file.stem}\n{leaflet_wms}\n\n")
                            f.write(f"// WFS Layer for {geojson_file.stem}\n{leaflet_wfs}\n")
                        
                        self.results['outputs'].append(str(leaflet_file))
            
            self.log_step(
                "publish_summary",
                f"Published {len(published_layers)} layers to GeoServer",
                details={'published_layers': published_layers}
            )
            
            return True
            
        except Exception as e:
            self.log_step("geoserver_publishing", f"Failed: {e}", success=False)
            return False
    
    def step_4_validation_and_export(self):
        """Step 4: Validate outputs and create export package."""
        print("\n" + "="*60)
        print("STEP 4: VALIDATION AND EXPORT")
        print("="*60)
        
        try:
            # 4.1: Validate all output files
            print("🔍 Validating output files...")
            valid_outputs = []
            invalid_outputs = []
            
            for output_file in self.results['outputs']:
                output_path = Path(output_file)
                if output_path.exists():
                    if output_path.suffix.lower() in ['.geojson', '.json']:
                        # Validate GeoJSON
                        try:
                            gdf = self.vector_processor.load_vector_data(output_path)
                            if len(gdf) > 0:
                                valid_outputs.append(output_file)
                            else:
                                invalid_outputs.append(f"{output_file} (empty)")
                        except Exception as e:
                            invalid_outputs.append(f"{output_file} (invalid: {e})")
                    else:
                        valid_outputs.append(output_file)
                else:
                    invalid_outputs.append(f"{output_file} (not found)")
            
            self.log_step(
                "validate_outputs",
                f"Validated {len(valid_outputs)} valid outputs, {len(invalid_outputs)} invalid",
                success=len(invalid_outputs) == 0,
                details={'valid': valid_outputs, 'invalid': invalid_outputs}
            )
            
            # 4.2: Create summary report
            print("📋 Creating workflow summary report...")
            
            summary_report = {
                'workflow_summary': {
                    'start_time': self.results['workflow_start'],
                    'end_time': datetime.now().isoformat(),
                    'total_steps': len(self.results['steps']),
                    'successful_steps': len([s for s in self.results['steps'] if s['success']]),
                    'failed_steps': len([s for s in self.results['steps'] if not s['success']]),
                    'total_outputs': len(self.results['outputs']),
                    'valid_outputs': len(valid_outputs)
                },
                'processing_steps': self.results['steps'],
                'output_files': valid_outputs,
                'errors': self.results['errors']
            }
            
            # Save summary report
            summary_file = PROCESSED_DATA_DIR / "workflow_summary.json"
            with open(summary_file, 'w') as f:
                json.dump(summary_report, f, indent=2)
            
            self.log_step(
                "create_summary",
                f"Created workflow summary: {summary_file}",
                details={'summary_file': str(summary_file)}
            )
            
            # 4.3: Create README for outputs
            print("📖 Creating output README...")
            
            readme_content = f"""# EU Geospatial Processing Workflow Results

Generated on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

## Summary
- Total processing steps: {summary_report['workflow_summary']['total_steps']}
- Successful steps: {summary_report['workflow_summary']['successful_steps']}
- Failed steps: {summary_report['workflow_summary']['failed_steps']}
- Output files generated: {summary_report['workflow_summary']['total_outputs']}

## Output Files

"""
            
            for i, output_file in enumerate(valid_outputs, 1):
                file_path = Path(output_file)
                readme_content += f"{i}. **{file_path.name}**\n"
                readme_content += f"   - Path: `{file_path}`\n"
                readme_content += f"   - Type: {file_path.suffix.upper()[1:]} file\n\n"
            
            readme_content += """## Usage

### Loading in Python
```python
import geopandas as gpd

# Load any GeoJSON file
gdf = gpd.read_file('path/to/file.geojson')
print(gdf.head())
```

### Loading in QGIS
1. Open QGIS
2. Go to Layer > Add Layer > Add Vector Layer
3. Browse to the output files and select them

### Web Mapping
Use the generated Leaflet JavaScript files to add layers to web maps.

## GeoServer Integration
If GeoServer is available, layers have been published and can be accessed via WMS/WFS services.
"""
            
            readme_file = PROCESSED_DATA_DIR / "README.md"
            with open(readme_file, 'w') as f:
                f.write(readme_content)
            
            self.log_step(
                "create_readme",
                f"Created output README: {readme_file}",
                details={'readme_file': str(readme_file)}
            )
            
            return True
            
        except Exception as e:
            self.log_step("validation_export", f"Failed: {e}", success=False)
            return False
    
    def run_complete_workflow(self):
        """Run the complete workflow."""
        print("🌍 EU GEOSPATIAL DATA PROCESSING WORKFLOW")
        print("=" * 80)
        print(f"Started at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print("=" * 80)
        
        # Run all workflow steps
        steps = [
            ("Data Setup", self.step_1_data_setup),
            ("Vector Processing", self.step_2_vector_processing),
            ("GeoServer Publishing", self.step_3_geoserver_publishing),
            ("Validation & Export", self.step_4_validation_and_export)
        ]
        
        successful_steps = 0
        
        for step_name, step_function in steps:
            try:
                success = step_function()
                if success:
                    successful_steps += 1
            except Exception as e:
                logger.error(f"Error in {step_name}: {e}")
                self.results['errors'].append(f"{step_name}: {e}")
        
        # Final summary
        print("\n" + "="*80)
        print("WORKFLOW COMPLETE")
        print("="*80)
        print(f"✅ Successful steps: {successful_steps}/{len(steps)}")
        print(f"📁 Output directory: {PROCESSED_DATA_DIR}")
        print(f"📊 Total outputs: {len(self.results['outputs'])}")
        
        if self.results['errors']:
            print(f"⚠️  Errors encountered: {len(self.results['errors'])}")
            for error in self.results['errors']:
                print(f"   - {error}")
        
        print(f"\n🕒 Completed at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        
        return successful_steps == len(steps)

def main():
    """Main function to run the complete workflow example."""
    try:
        workflow = WorkflowExample()
        success = workflow.run_complete_workflow()
        
        if success:
            print("\n🎉 Workflow completed successfully!")
            print("\n📋 Next steps:")
            print("   1. Check the processed data in the 'data/processed' directory")
            print("   2. Start the web server: python run_server.py")
            print("   3. Open http://127.0.0.1:8000/map to view the results")
            print("   4. Explore the API documentation at http://127.0.0.1:8000/docs")
        else:
            print("\n⚠️  Workflow completed with some errors.")
            print("   Check the logs for details.")
        
        return 0 if success else 1
        
    except KeyboardInterrupt:
        print("\n👋 Workflow interrupted by user")
        return 1
    except Exception as e:
        print(f"\n❌ Workflow failed: {e}")
        logger.error(f"Workflow failed: {e}")
        return 1

if __name__ == "__main__":
    sys.exit(main())