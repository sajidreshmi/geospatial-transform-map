"""GeoServer integration service for publishing geospatial data."""

import json
import requests
from pathlib import Path
from typing import Dict, List, Optional, Union, Any
from urllib.parse import urljoin

from ..utils.logger import get_logger

logger = get_logger(__name__)

class GeoServerService:
    """Service for interacting with GeoServer REST API."""
    
    def __init__(self, base_url: str, username: str, password: str):
        """Initialize GeoServer service.
        
        Args:
            base_url: GeoServer base URL (e.g., 'http://localhost:8080/geoserver')
            username: GeoServer username
            password: GeoServer password
        """
        self.base_url = base_url.rstrip('/')
        self.rest_url = f"{self.base_url}/rest"
        self.auth = (username, password)
        self.session = requests.Session()
        self.session.auth = self.auth
        
        # Test connection
        self._test_connection()
    
    def _test_connection(self) -> bool:
        """Test connection to GeoServer.
        
        Returns:
            True if connection successful
        """
        try:
            response = self.session.get(f"{self.rest_url}/about/version")
            if response.status_code == 200:
                logger.info("Successfully connected to GeoServer")
                return True
            else:
                logger.error(f"Failed to connect to GeoServer: {response.status_code}")
                return False
        except Exception as e:
            logger.error(f"Error connecting to GeoServer: {e}")
            return False
    
    def create_workspace(self, workspace_name: str) -> Dict[str, Any]:
        """Create a new workspace in GeoServer.
        
        Args:
            workspace_name: Name of the workspace to create
            
        Returns:
            Dictionary with creation results
        """
        url = f"{self.rest_url}/workspaces"
        
        workspace_data = {
            "workspace": {
                "name": workspace_name
            }
        }
        
        try:
            # Check if workspace already exists
            existing = self.session.get(f"{url}/{workspace_name}")
            if existing.status_code == 200:
                logger.info(f"Workspace '{workspace_name}' already exists")
                return {
                    'success': True,
                    'workspace': workspace_name,
                    'created': False,
                    'message': 'Workspace already exists'
                }
            
            # Create new workspace
            response = self.session.post(
                url,
                json=workspace_data,
                headers={'Content-Type': 'application/json'}
            )
            
            if response.status_code == 201:
                logger.info(f"Successfully created workspace: {workspace_name}")
                return {
                    'success': True,
                    'workspace': workspace_name,
                    'created': True,
                    'message': 'Workspace created successfully'
                }
            else:
                logger.error(f"Failed to create workspace: {response.status_code} - {response.text}")
                return {
                    'success': False,
                    'error': f"HTTP {response.status_code}: {response.text}"
                }
                
        except Exception as e:
            logger.error(f"Error creating workspace: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def create_datastore(self, workspace: str, datastore_name: str, 
                        datastore_type: str = 'shapefile',
                        connection_params: Optional[Dict] = None) -> Dict[str, Any]:
        """Create a new datastore in GeoServer.
        
        Args:
            workspace: Workspace name
            datastore_name: Name of the datastore
            datastore_type: Type of datastore ('shapefile', 'postgis', 'directory')
            connection_params: Connection parameters for the datastore
            
        Returns:
            Dictionary with creation results
        """
        url = f"{self.rest_url}/workspaces/{workspace}/datastores"
        
        if datastore_type == 'shapefile':
            datastore_data = {
                "dataStore": {
                    "name": datastore_name,
                    "type": "Shapefile",
                    "enabled": True,
                    "connectionParameters": {
                        "url": connection_params.get('url', 'file:data/shapefiles/')
                    }
                }
            }
        elif datastore_type == 'postgis':
            datastore_data = {
                "dataStore": {
                    "name": datastore_name,
                    "type": "PostGIS",
                    "enabled": True,
                    "connectionParameters": {
                        "host": connection_params.get('host', 'localhost'),
                        "port": connection_params.get('port', '5432'),
                        "database": connection_params.get('database', 'gis'),
                        "user": connection_params.get('user', 'postgres'),
                        "passwd": connection_params.get('password', ''),
                        "dbtype": "postgis"
                    }
                }
            }
        else:
            return {
                'success': False,
                'error': f"Unsupported datastore type: {datastore_type}"
            }
        
        try:
            # Check if datastore already exists
            existing = self.session.get(f"{url}/{datastore_name}")
            if existing.status_code == 200:
                logger.info(f"Datastore '{datastore_name}' already exists")
                return {
                    'success': True,
                    'datastore': datastore_name,
                    'created': False,
                    'message': 'Datastore already exists'
                }
            
            # Create new datastore
            response = self.session.post(
                url,
                json=datastore_data,
                headers={'Content-Type': 'application/json'}
            )
            
            if response.status_code == 201:
                logger.info(f"Successfully created datastore: {datastore_name}")
                return {
                    'success': True,
                    'datastore': datastore_name,
                    'created': True,
                    'message': 'Datastore created successfully'
                }
            else:
                logger.error(f"Failed to create datastore: {response.status_code} - {response.text}")
                return {
                    'success': False,
                    'error': f"HTTP {response.status_code}: {response.text}"
                }
                
        except Exception as e:
            logger.error(f"Error creating datastore: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def upload_shapefile(self, workspace: str, datastore: str, 
                        shapefile_path: Union[str, Path],
                        layer_name: Optional[str] = None) -> Dict[str, Any]:
        """Upload shapefile to GeoServer.
        
        Args:
            workspace: Workspace name
            datastore: Datastore name
            shapefile_path: Path to shapefile (.shp)
            layer_name: Optional layer name (defaults to filename)
            
        Returns:
            Dictionary with upload results
        """
        shapefile_path = Path(shapefile_path)
        
        if not shapefile_path.exists():
            return {
                'success': False,
                'error': f"Shapefile not found: {shapefile_path}"
            }
        
        if layer_name is None:
            layer_name = shapefile_path.stem
        
        # Create ZIP file with all shapefile components
        import zipfile
        import tempfile
        
        shapefile_dir = shapefile_path.parent
        shapefile_base = shapefile_path.stem
        
        # Required shapefile components
        required_extensions = ['.shp', '.shx', '.dbf']
        optional_extensions = ['.prj', '.cpg', '.sbn', '.sbx']
        
        with tempfile.NamedTemporaryFile(suffix='.zip', delete=False) as temp_zip:
            with zipfile.ZipFile(temp_zip.name, 'w') as zf:
                # Add required files
                for ext in required_extensions:
                    file_path = shapefile_dir / f"{shapefile_base}{ext}"
                    if file_path.exists():
                        zf.write(file_path, f"{shapefile_base}{ext}")
                    else:
                        return {
                            'success': False,
                            'error': f"Required shapefile component missing: {file_path}"
                        }
                
                # Add optional files
                for ext in optional_extensions:
                    file_path = shapefile_dir / f"{shapefile_base}{ext}"
                    if file_path.exists():
                        zf.write(file_path, f"{shapefile_base}{ext}")
            
            # Upload ZIP file
            url = f"{self.rest_url}/workspaces/{workspace}/datastores/{datastore}/file.shp"
            
            try:
                with open(temp_zip.name, 'rb') as zip_file:
                    response = self.session.put(
                        url,
                        data=zip_file,
                        headers={'Content-Type': 'application/zip'},
                        params={'filename': f"{layer_name}.zip"}
                    )
                
                if response.status_code == 201:
                    logger.info(f"Successfully uploaded shapefile: {layer_name}")
                    
                    # Get layer info
                    layer_info = self.get_layer_info(workspace, layer_name)
                    
                    return {
                        'success': True,
                        'layer_name': layer_name,
                        'workspace': workspace,
                        'datastore': datastore,
                        'wms_url': f"{self.base_url}/wms",
                        'wfs_url': f"{self.base_url}/wfs",
                        'layer_info': layer_info
                    }
                else:
                    logger.error(f"Failed to upload shapefile: {response.status_code} - {response.text}")
                    return {
                        'success': False,
                        'error': f"HTTP {response.status_code}: {response.text}"
                    }
                    
            except Exception as e:
                logger.error(f"Error uploading shapefile: {e}")
                return {
                    'success': False,
                    'error': str(e)
                }
            finally:
                # Clean up temporary file
                Path(temp_zip.name).unlink(missing_ok=True)
    
    def publish_layer(self, workspace: str, datastore: str, layer_name: str,
                     title: Optional[str] = None, abstract: Optional[str] = None,
                     srs: str = 'EPSG:4326') -> Dict[str, Any]:
        """Publish a layer in GeoServer.
        
        Args:
            workspace: Workspace name
            datastore: Datastore name
            layer_name: Layer name
            title: Layer title
            abstract: Layer description
            srs: Spatial reference system
            
        Returns:
            Dictionary with publishing results
        """
        url = f"{self.rest_url}/workspaces/{workspace}/datastores/{datastore}/featuretypes"
        
        layer_data = {
            "featureType": {
                "name": layer_name,
                "title": title or layer_name,
                "abstract": abstract or f"Layer {layer_name}",
                "srs": srs,
                "enabled": True
            }
        }
        
        try:
            response = self.session.post(
                url,
                json=layer_data,
                headers={'Content-Type': 'application/json'}
            )
            
            if response.status_code == 201:
                logger.info(f"Successfully published layer: {layer_name}")
                return {
                    'success': True,
                    'layer_name': layer_name,
                    'workspace': workspace,
                    'wms_url': f"{self.base_url}/wms",
                    'wfs_url': f"{self.base_url}/wfs"
                }
            else:
                logger.error(f"Failed to publish layer: {response.status_code} - {response.text}")
                return {
                    'success': False,
                    'error': f"HTTP {response.status_code}: {response.text}"
                }
                
        except Exception as e:
            logger.error(f"Error publishing layer: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def get_layer_info(self, workspace: str, layer_name: str) -> Dict[str, Any]:
        """Get layer information from GeoServer.
        
        Args:
            workspace: Workspace name
            layer_name: Layer name
            
        Returns:
            Dictionary with layer information
        """
        url = f"{self.rest_url}/workspaces/{workspace}/layers/{layer_name}"
        
        try:
            response = self.session.get(url, headers={'Accept': 'application/json'})
            
            if response.status_code == 200:
                return response.json()
            else:
                logger.error(f"Failed to get layer info: {response.status_code}")
                return {}
                
        except Exception as e:
            logger.error(f"Error getting layer info: {e}")
            return {}
    
    def list_workspaces(self) -> List[str]:
        """List all workspaces in GeoServer.
        
        Returns:
            List of workspace names
        """
        url = f"{self.rest_url}/workspaces"
        
        try:
            response = self.session.get(url, headers={'Accept': 'application/json'})
            
            if response.status_code == 200:
                data = response.json()
                workspaces = [ws['name'] for ws in data.get('workspaces', {}).get('workspace', [])]
                return workspaces
            else:
                logger.error(f"Failed to list workspaces: {response.status_code}")
                return []
                
        except Exception as e:
            logger.error(f"Error listing workspaces: {e}")
            return []
    
    def list_layers(self, workspace: str) -> List[str]:
        """List all layers in a workspace.
        
        Args:
            workspace: Workspace name
            
        Returns:
            List of layer names
        """
        url = f"{self.rest_url}/workspaces/{workspace}/layers"
        
        try:
            response = self.session.get(url, headers={'Accept': 'application/json'})
            
            if response.status_code == 200:
                data = response.json()
                layers = [layer['name'] for layer in data.get('layers', {}).get('layer', [])]
                return layers
            else:
                logger.error(f"Failed to list layers: {response.status_code}")
                return []
                
        except Exception as e:
            logger.error(f"Error listing layers: {e}")
            return []
    
    def delete_layer(self, workspace: str, layer_name: str) -> Dict[str, Any]:
        """Delete a layer from GeoServer.
        
        Args:
            workspace: Workspace name
            layer_name: Layer name
            
        Returns:
            Dictionary with deletion results
        """
        url = f"{self.rest_url}/workspaces/{workspace}/layers/{layer_name}"
        
        try:
            response = self.session.delete(url, params={'recurse': 'true'})
            
            if response.status_code == 200:
                logger.info(f"Successfully deleted layer: {layer_name}")
                return {
                    'success': True,
                    'layer_name': layer_name,
                    'message': 'Layer deleted successfully'
                }
            else:
                logger.error(f"Failed to delete layer: {response.status_code} - {response.text}")
                return {
                    'success': False,
                    'error': f"HTTP {response.status_code}: {response.text}"
                }
                
        except Exception as e:
            logger.error(f"Error deleting layer: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def generate_leaflet_code(self, workspace: str, layer_name: str,
                             service_type: str = 'wms') -> str:
        """Generate Leaflet JavaScript code for displaying the layer.
        
        Args:
            workspace: Workspace name
            layer_name: Layer name
            service_type: Service type ('wms' or 'wfs')
            
        Returns:
            Leaflet JavaScript code as string
        """
        if service_type.lower() == 'wms':
            code = f"""
// Add WMS layer to Leaflet map
var {layer_name.replace('-', '_')}Layer = L.tileLayer.wms('{self.base_url}/wms', {{
    layers: '{workspace}:{layer_name}',
    format: 'image/png',
    transparent: true,
    attribution: 'GeoServer'
}});

// Add to map
{layer_name.replace('-', '_')}Layer.addTo(map);
"""
        else:  # WFS
            code = f"""
// Add WFS layer to Leaflet map
fetch('{self.base_url}/wfs?service=WFS&version=1.0.0&request=GetFeature&typeName={workspace}:{layer_name}&outputFormat=application/json')
    .then(response => response.json())
    .then(data => {{
        var {layer_name.replace('-', '_')}Layer = L.geoJSON(data, {{
            style: {{
                color: '#3388ff',
                weight: 2,
                opacity: 0.8,
                fillOpacity: 0.3
            }}
        }});
        {layer_name.replace('-', '_')}Layer.addTo(map);
    }})
    .catch(error => console.error('Error loading WFS layer:', error));
"""
        
        return code.strip()