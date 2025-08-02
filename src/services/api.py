"""FastAPI web service for geospatial data processing."""

import os
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Union, Any

from fastapi import FastAPI, HTTPException, UploadFile, File, Form, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field
from datetime import datetime
import uvicorn

# Add project root to path for imports
import sys
from pathlib import Path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from src.processors.vector_processor import VectorProcessor
from src.processors.raster_processor import RasterProcessor
from src.services.geoserver_service import GeoServerService
from src.utils.logger import get_logger, setup_logging
from src.utils.validation import validate_processing_parameters
from config.settings import (
    WEB_CONFIG, GEOSERVER_CONFIG, PROCESSED_DATA_DIR, 
    RAW_DATA_DIR, BASE_DIR
)

# Setup logging
setup_logging()
logger = get_logger(__name__)

# Initialize FastAPI app
app = FastAPI(
    title="EU Geospatial Data Processing API",
    description="A comprehensive API for processing and analyzing European geospatial data",
    version="1.0.0"
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=WEB_CONFIG["cors_origins"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static files
static_dir = BASE_DIR / "web" / "static"
static_dir.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

# Initialize processors
vector_processor = VectorProcessor()
raster_processor = RasterProcessor()

# Initialize GeoServer service (optional)
try:
    geoserver_service = GeoServerService(
        GEOSERVER_CONFIG["url"],
        GEOSERVER_CONFIG["username"],
        GEOSERVER_CONFIG["password"]
    )
except Exception as e:
    logger.warning(f"GeoServer not available: {e}")
    geoserver_service = None

# Pydantic models
class ProcessingRequest(BaseModel):
    """Request model for processing operations."""
    input_path: str = Field(..., description="Path to input file")
    output_path: Optional[str] = Field(None, description="Path to output file")
    target_crs: Optional[str] = Field(None, description="Target CRS (e.g., EPSG:4326)")
    output_format: str = Field("geojson", description="Output format")
    operations: Optional[List[Dict]] = Field(None, description="List of operations to perform")

class BufferRequest(BaseModel):
    """Request model for buffer operations."""
    input_path: str = Field(..., description="Path to input vector file")
    output_path: Optional[str] = Field(None, description="Path to output file")
    distance: float = Field(..., description="Buffer distance")
    resolution: int = Field(16, description="Buffer resolution")
    target_crs: Optional[str] = Field(None, description="Target CRS")
    output_format: str = Field("geojson", description="Output format")

class ClipRequest(BaseModel):
    """Request model for clipping operations."""
    input_path: str = Field(..., description="Path to input file")
    boundary_path: str = Field(..., description="Path to boundary file")
    output_path: Optional[str] = Field(None, description="Path to output file")
    target_crs: Optional[str] = Field(None, description="Target CRS")
    output_format: str = Field("geojson", description="Output format")

class GeoServerPublishRequest(BaseModel):
    """Request model for GeoServer publishing."""
    file_path: str = Field(..., description="Path to file to publish")
    workspace: str = Field(..., description="GeoServer workspace")
    layer_name: Optional[str] = Field(None, description="Layer name")
    title: Optional[str] = Field(None, description="Layer title")
    abstract: Optional[str] = Field(None, description="Layer description")

# API Routes

@app.get("/")
async def root():
    """Redirect to map viewer."""
    from fastapi.responses import RedirectResponse
    return RedirectResponse(url="/map")

@app.get("/api/health")
async def health_check():
    """Health check endpoint."""
    from datetime import datetime
    return {"status": "healthy", "timestamp": datetime.now().isoformat()}

@app.get("/api/files")
async def list_files():
    """List available data files."""
    try:
        files = []
        data_dirs = ["data/sample", "data/processed", "data/raw"]
        
        for dir_name in data_dirs:
            dir_path = BASE_DIR / dir_name
            if dir_path.exists():
                for file_path in dir_path.glob("*.geojson"):
                    files.append({
                        "name": file_path.name,
                        "path": str(file_path.relative_to(BASE_DIR)),
                        "size": file_path.stat().st_size,
                        "type": "geojson",
                        "category": dir_name.split("/")[-1]
                    })
        
        return {"files": files}
    except Exception as e:
        logger.error(f"Error listing files: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/files/{filename}")
async def get_file(filename: str):
    """Serve individual data files."""
    try:
        # Check in all data directories
        data_dirs = [
            Path("data/sample"),
            Path("data/processed"), 
            Path("data/raw")
        ]
        
        for data_dir in data_dirs:
            file_path = data_dir / filename
            if file_path.exists():
                from fastapi.responses import FileResponse
                return FileResponse(
                    path=str(file_path),
                    media_type='application/json',
                    filename=filename
                )
        
        raise HTTPException(status_code=404, detail=f"File {filename} not found")
    except Exception as e:
        logger.error(f"Error serving file {filename}: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/geoserver/layers")
async def list_geoserver_layers():
    """List available GeoServer layers."""
    try:
        # Since GeoServer is not running, return empty list
        return {"layers": []}
    except Exception as e:
        logger.error(f"Error listing GeoServer layers: {str(e)}")
        return {"layers": []}

@app.post("/api/setup-data")
async def setup_sample_data():
    """Setup sample data endpoint."""
    try:
        from src.utils.data_downloader import DataDownloader
        downloader = DataDownloader()
        
        # Download sample datasets
        download_results = downloader.download_all_sample_data()
        
        # Create dummy agricultural data
        dummy_results = downloader.create_dummy_agricultural_data()
        
        return {
            "success": True,
            "message": "Sample data setup completed",
            "download_results": download_results,
            "dummy_results": dummy_results
        }
    except Exception as e:
        logger.error(f"Error setting up sample data: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/demo/vector")
async def run_vector_demo():
    """Run vector processing demonstration."""
    try:
        # Use already imported modules
        from config.settings import SAMPLE_DATA_DIR, PROCESSED_DATA_DIR, EU_CRS
        
        processor = VectorProcessor()
        results = []
        
        # Process EU countries if available
        countries_file = SAMPLE_DATA_DIR / "eu_countries.geojson"
        if countries_file.exists():
            # Load and reproject
            countries_gdf = processor.load_vector_data(countries_file)
            countries_eu_crs = processor.reproject(countries_gdf, EU_CRS)
            
            # Export reprojected data
            countries_output = PROCESSED_DATA_DIR / "eu_countries_laea.geojson"
            result = processor.export(countries_eu_crs, countries_output, 'geojson')
            results.append({"operation": "reproject_countries", "result": result})
            
            # Create buffer
            countries_buffered = processor.buffer(countries_eu_crs, distance=50000)
            buffer_output = PROCESSED_DATA_DIR / "eu_countries_buffer_50km.geojson"
            result = processor.export(countries_buffered, buffer_output, 'geojson')
            results.append({"operation": "buffer_countries", "result": result})
        
        return {
            "success": True,
            "message": "Vector processing demo completed",
            "operations": results
        }
    except Exception as e:
        logger.error(f"Error in vector demo: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# Vector Processing Endpoints

@app.post("/api/vector/process")
async def process_vector(request: ProcessingRequest):
    """Process vector data with multiple operations."""
    try:
        # Validate parameters
        validation = validate_processing_parameters(request.dict())
        if not validation['valid']:
            raise HTTPException(status_code=400, detail=validation['issues'])
        
        # Process the file
        result = vector_processor.process_file(
            input_path=request.input_path,
            output_path=request.output_path,
            operations=request.operations,
            target_crs=request.target_crs,
            output_format=request.output_format
        )
        
        if result['success']:
            return result
        else:
            raise HTTPException(status_code=500, detail=result['error'])
            
    except Exception as e:
        logger.error(f"Vector processing failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/vector/buffer")
async def buffer_vector(request: BufferRequest):
    """Create buffer around vector features."""
    try:
        # Load data
        gdf = vector_processor.load_vector_data(request.input_path)
        
        # Reproject if needed
        if request.target_crs:
            gdf = vector_processor.reproject(gdf, request.target_crs)
        
        # Create buffer
        buffered_gdf = vector_processor.buffer(gdf, request.distance, request.resolution)
        
        # Export if output path provided
        if request.output_path:
            result = vector_processor.export(buffered_gdf, request.output_path, request.output_format)
            return result
        else:
            return {
                'success': True,
                'feature_count': len(buffered_gdf),
                'crs': str(buffered_gdf.crs),
                'bounds': buffered_gdf.total_bounds.tolist()
            }
            
    except Exception as e:
        logger.error(f"Buffer operation failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/vector/clip")
async def clip_vector(request: ClipRequest):
    """Clip vector data to boundary."""
    try:
        # Load data
        gdf = vector_processor.load_vector_data(request.input_path)
        boundary_gdf = vector_processor.load_vector_data(request.boundary_path)
        
        # Reproject if needed
        if request.target_crs:
            gdf = vector_processor.reproject(gdf, request.target_crs)
            boundary_gdf = vector_processor.reproject(boundary_gdf, request.target_crs)
        
        # Clip data
        clipped_gdf = vector_processor.clip(gdf, boundary_gdf)
        
        # Export if output path provided
        if request.output_path:
            result = vector_processor.export(clipped_gdf, request.output_path, request.output_format)
            return result
        else:
            return {
                'success': True,
                'feature_count': len(clipped_gdf),
                'crs': str(clipped_gdf.crs),
                'bounds': clipped_gdf.total_bounds.tolist()
            }
            
    except Exception as e:
        logger.error(f"Clip operation failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# Raster Processing Endpoints

@app.get("/api/raster/info")
async def get_raster_info(file_path: str):
    """Get raster file information."""
    try:
        info = raster_processor.get_raster_info(file_path)
        return info
    except Exception as e:
        logger.error(f"Failed to get raster info: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/raster/reproject")
async def reproject_raster(input_path: str, output_path: str, target_crs: str, 
                          resampling_method: str = "nearest"):
    """Reproject raster to target CRS."""
    try:
        result = raster_processor.reproject_raster(
            input_path=input_path,
            output_path=output_path,
            target_crs=target_crs,
            resampling_method=resampling_method
        )
        
        if result['success']:
            return result
        else:
            raise HTTPException(status_code=500, detail=result['error'])
            
    except Exception as e:
        logger.error(f"Raster reprojection failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/raster/clip")
async def clip_raster(raster_path: str, boundary_path: str, output_path: str, 
                     crop: bool = True):
    """Clip raster to vector boundary."""
    try:
        result = raster_processor.clip_to_boundary(
            raster_path=raster_path,
            boundary_path=boundary_path,
            output_path=output_path,
            crop=crop
        )
        
        if result['success']:
            return result
        else:
            raise HTTPException(status_code=500, detail=result['error'])
            
    except Exception as e:
        logger.error(f"Raster clipping failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/raster/statistics")
async def calculate_raster_statistics(raster_path: str, boundary_path: Optional[str] = None):
    """Calculate raster statistics."""
    try:
        result = raster_processor.calculate_statistics(
            raster_path=raster_path,
            boundary_path=boundary_path
        )
        
        if result['success']:
            return result
        else:
            raise HTTPException(status_code=500, detail=result['error'])
            
    except Exception as e:
        logger.error(f"Statistics calculation failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# GeoServer Endpoints

@app.post("/api/geoserver/publish")
async def publish_to_geoserver(request: GeoServerPublishRequest):
    """Publish layer to GeoServer."""
    if not geoserver_service:
        raise HTTPException(status_code=503, detail="GeoServer service not available")
    
    try:
        # Create workspace if it doesn't exist
        workspace_result = geoserver_service.create_workspace(request.workspace)
        
        # Upload shapefile
        result = geoserver_service.upload_shapefile(
            workspace=request.workspace,
            datastore="default_datastore",
            shapefile_path=request.file_path,
            layer_name=request.layer_name
        )
        
        if result['success']:
            # Generate Leaflet code
            leaflet_wms = geoserver_service.generate_leaflet_code(
                request.workspace, 
                result['layer_name'], 
                'wms'
            )
            leaflet_wfs = geoserver_service.generate_leaflet_code(
                request.workspace, 
                result['layer_name'], 
                'wfs'
            )
            
            result['leaflet_code'] = {
                'wms': leaflet_wms,
                'wfs': leaflet_wfs
            }
            
            return result
        else:
            raise HTTPException(status_code=500, detail=result['error'])
            
    except Exception as e:
        logger.error(f"GeoServer publishing failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/geoserver/workspaces")
async def list_workspaces():
    """List all GeoServer workspaces."""
    if not geoserver_service:
        raise HTTPException(status_code=503, detail="GeoServer service not available")
    
    try:
        workspaces = geoserver_service.list_workspaces()
        return {"workspaces": workspaces}
    except Exception as e:
        logger.error(f"Failed to list workspaces: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/geoserver/layers/{workspace}")
async def list_layers(workspace: str):
    """List all layers in a workspace."""
    if not geoserver_service:
        raise HTTPException(status_code=503, detail="GeoServer service not available")
    
    try:
        layers = geoserver_service.list_layers(workspace)
        return {"layers": layers}
    except Exception as e:
        logger.error(f"Failed to list layers: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# File Management Endpoints

@app.post("/api/files/upload")
async def upload_file(file: UploadFile = File(...), 
                     destination: str = Form("raw")):
    """Upload a file to the server."""
    try:
        # Determine destination directory
        if destination == "raw":
            dest_dir = RAW_DATA_DIR
        elif destination == "processed":
            dest_dir = PROCESSED_DATA_DIR
        else:
            raise HTTPException(status_code=400, detail="Invalid destination")
        
        # Save file
        file_path = dest_dir / file.filename
        with open(file_path, "wb") as buffer:
            content = await file.read()
            buffer.write(content)
        
        logger.info(f"Uploaded file: {file_path}")
        
        return {
            "success": True,
            "filename": file.filename,
            "path": str(file_path),
            "size": len(content)
        }
        
    except Exception as e:
        logger.error(f"File upload failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/files/list")
async def list_files(directory: str = "raw"):
    """List files in a directory."""
    try:
        if directory == "raw":
            target_dir = RAW_DATA_DIR
        elif directory == "processed":
            target_dir = PROCESSED_DATA_DIR
        else:
            raise HTTPException(status_code=400, detail="Invalid directory")
        
        files = []
        for file_path in target_dir.iterdir():
            if file_path.is_file():
                files.append({
                    "name": file_path.name,
                    "path": str(file_path),
                    "size": file_path.stat().st_size,
                    "extension": file_path.suffix
                })
        
        return {"files": files}
        
    except Exception as e:
        logger.error(f"Failed to list files: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/files/download")
async def download_file(file_path: str):
    """Download a file from the server."""
    try:
        file_path = Path(file_path)
        
        if not file_path.exists():
            raise HTTPException(status_code=404, detail="File not found")
        
        return FileResponse(
            path=str(file_path),
            filename=file_path.name,
            media_type='application/octet-stream'
        )
        
    except Exception as e:
        logger.error(f"File download failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# Map Viewer Endpoint

@app.get("/map")
async def map_viewer():
    """Serve the map viewer HTML page."""
    template_path = BASE_DIR / "web" / "templates" / "map_viewer.html"
    return FileResponse(str(template_path))

if __name__ == "__main__":
    uvicorn.run(
        "src.services.api:app",
        host=WEB_CONFIG["host"],
        port=WEB_CONFIG["port"],
        reload=WEB_CONFIG["debug"]
    )