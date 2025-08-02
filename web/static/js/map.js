/**
 * EU Geospatial Data Viewer - Map JavaScript
 * Handles map initialization, layer management, and user interactions
 */

// Global variables
let map;
let layerControl;
let baseMaps = {};
let overlayMaps = {};
let currentLayers = [];
let featureGroups = {};

// API base URL
const API_BASE = window.location.origin;

// Initialize map when page loads
document.addEventListener('DOMContentLoaded', function() {
    initializeMap();
    loadAvailableLayers();
    checkSystemStatus();
});

/**
 * Initialize the Leaflet map
 */
function initializeMap() {
    // Create map centered on Europe
    map = L.map('map', {
        center: [54.5, 15.0], // Central Europe
        zoom: 4,
        zoomControl: true,
        attributionControl: true
    });

    // Define base maps
    baseMaps = {
        'OpenStreetMap': L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
            attribution: '© OpenStreetMap contributors',
            maxZoom: 19
        }),
        'Satellite': L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', {
            attribution: 'Tiles © Esri',
            maxZoom: 19
        }),
        'Terrain': L.tileLayer('https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png', {
            attribution: 'Map data: © OpenStreetMap contributors, SRTM | Map style: © OpenTopoMap',
            maxZoom: 17
        }),
        'CartoDB Light': L.tileLayer('https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png', {
            attribution: '© OpenStreetMap contributors © CARTO',
            maxZoom: 19
        })
    };

    // Add default base map
    baseMaps['OpenStreetMap'].addTo(map);

    // Initialize layer control
    layerControl = L.control.layers(baseMaps, overlayMaps, {
        position: 'topright',
        collapsed: false
    }).addTo(map);

    // Add scale control
    L.control.scale({
        position: 'bottomleft',
        metric: true,
        imperial: false
    }).addTo(map);

    // Add click handler for feature info
    map.on('click', onMapClick);

    console.log('Map initialized successfully');
}

/**
 * Handle map click events
 */
function onMapClick(e) {
    const lat = e.latlng.lat.toFixed(6);
    const lng = e.latlng.lng.toFixed(6);
    
    let infoHtml = `
        <div class="feature-info">
            <strong>Coordinates:</strong><br>
            Latitude: ${lat}<br>
            Longitude: ${lng}
        </div>
    `;
    
    // Check if click intersects with any loaded features
    let foundFeature = false;
    
    map.eachLayer(function(layer) {
        if (layer.feature && layer.getBounds && layer.getBounds().contains(e.latlng)) {
            foundFeature = true;
            const props = layer.feature.properties;
            
            infoHtml += `
                <div class="feature-info mt-2">
                    <strong>Feature Properties:</strong><br>
            `;
            
            for (const [key, value] of Object.entries(props)) {
                if (value !== null && value !== undefined) {
                    infoHtml += `${key}: ${value}<br>`;
                }
            }
            
            infoHtml += '</div>';
        }
    });
    
    if (!foundFeature) {
        infoHtml += '<div class="text-muted mt-2">No features found at this location</div>';
    }
    
    document.getElementById('featureInfo').innerHTML = infoHtml;
}

/**
 * Load available layers from the API
 */
async function loadAvailableLayers() {
    try {
        // Load processed files
        const response = await fetch(`${API_BASE}/api/files`);
        const data = await response.json();
        
        const layerListElement = document.getElementById('layerList');
        layerListElement.innerHTML = '';
        
        if (data.files && data.files.length > 0) {
            data.files.forEach(file => {
                if (file.name.endsWith('.geojson') || file.name.endsWith('.json')) {
                    addLayerToList(file.name, file.path, 'geojson');
                }
            });
        }
        
        // Try to load GeoServer layers
        try {
            const geoserverResponse = await fetch(`${API_BASE}/api/geoserver/layers`);
            const geoserverData = await geoserverResponse.json();
            
            if (geoserverData.layers && geoserverData.layers.length > 0) {
                geoserverData.layers.forEach(layer => {
                    addLayerToList(layer.name, layer.workspace, 'wms');
                });
            }
        } catch (error) {
            console.warn('GeoServer layers not available:', error);
        }
        
        if (layerListElement.children.length === 0) {
            layerListElement.innerHTML = `
                <div class="text-muted text-center py-3">
                    <i class="fas fa-exclamation-circle"></i><br>
                    No layers available<br>
                    <small>Try loading sample data first</small>
                </div>
            `;
        }
        
    } catch (error) {
        console.error('Error loading layers:', error);
        document.getElementById('layerList').innerHTML = `
            <div class="text-danger text-center py-3">
                <i class="fas fa-exclamation-triangle"></i><br>
                Error loading layers
            </div>
        `;
    }
}

/**
 * Add a layer to the layer list UI
 */
function addLayerToList(name, path, type) {
    const layerListElement = document.getElementById('layerList');
    
    const layerItem = document.createElement('div');
    layerItem.className = 'layer-item';
    layerItem.innerHTML = `
        <div class="d-flex justify-content-between align-items-center">
            <div>
                <span class="status-indicator status-success"></span>
                <strong>${name}</strong>
                <br>
                <small class="text-muted">${type.toUpperCase()}</small>
            </div>
            <div>
                <button class="btn btn-sm btn-outline-primary" onclick="loadLayer('${name}', '${path}', '${type}')">
                    <i class="fas fa-eye"></i>
                </button>
                <button class="btn btn-sm btn-outline-danger" onclick="removeLayer('${name}')">
                    <i class="fas fa-eye-slash"></i>
                </button>
            </div>
        </div>
    `;
    
    layerListElement.appendChild(layerItem);
}

/**
 * Load a layer onto the map
 */
async function loadLayer(name, path, type) {
    try {
        // Remove existing layer if present
        removeLayer(name);
        
        let layer;
        
        if (type === 'geojson') {
            // Load GeoJSON from API
            const response = await fetch(`${API_BASE}/api/files/${encodeURIComponent(path.split('/').pop())}`);
            const geojsonData = await response.json();
            
            layer = L.geoJSON(geojsonData, {
                style: function(feature) {
                    return {
                        color: '#3388ff',
                        weight: 2,
                        opacity: 0.8,
                        fillOpacity: 0.3
                    };
                },
                onEachFeature: function(feature, layer) {
                    if (feature.properties) {
                        let popupContent = '<div><strong>Properties:</strong><br>';
                        for (const [key, value] of Object.entries(feature.properties)) {
                            if (value !== null && value !== undefined) {
                                popupContent += `${key}: ${value}<br>`;
                            }
                        }
                        popupContent += '</div>';
                        layer.bindPopup(popupContent);
                    }
                }
            });
            
        } else if (type === 'wms') {
            // Load WMS layer from GeoServer
            const geoserverUrl = 'http://localhost:8080/geoserver'; // Default GeoServer URL
            layer = L.tileLayer.wms(`${geoserverUrl}/wms`, {
                layers: `${path}:${name}`,
                format: 'image/png',
                transparent: true,
                attribution: 'GeoServer'
            });
        }
        
        if (layer) {
            layer.addTo(map);
            featureGroups[name] = layer;
            
            // Add to layer control
            layerControl.addOverlay(layer, name);
            
            // Fit map to layer bounds if it's a vector layer
            if (type === 'geojson' && layer.getBounds) {
                map.fitBounds(layer.getBounds(), { padding: [20, 20] });
            }
            
            // Update layer item status
            updateLayerStatus(name, 'active');
            
            console.log(`Layer '${name}' loaded successfully`);
        }
        
    } catch (error) {
        console.error(`Error loading layer '${name}':`, error);
        updateLayerStatus(name, 'error');
        alert(`Error loading layer: ${error.message}`);
    }
}

/**
 * Remove a layer from the map
 */
function removeLayer(name) {
    if (featureGroups[name]) {
        map.removeLayer(featureGroups[name]);
        layerControl.removeLayer(featureGroups[name]);
        delete featureGroups[name];
        updateLayerStatus(name, 'inactive');
        console.log(`Layer '${name}' removed`);
    }
}

/**
 * Update layer status indicator
 */
function updateLayerStatus(name, status) {
    const layerItems = document.querySelectorAll('.layer-item');
    layerItems.forEach(item => {
        if (item.textContent.includes(name)) {
            const indicator = item.querySelector('.status-indicator');
            indicator.className = 'status-indicator';
            
            if (status === 'active') {
                indicator.classList.add('status-success');
                item.classList.add('active');
            } else if (status === 'error') {
                indicator.classList.add('status-error');
                item.classList.remove('active');
            } else {
                indicator.classList.add('status-success');
                item.classList.remove('active');
            }
        }
    });
}

/**
 * Load sample data
 */
async function loadSampleData(event) {
    try {
        const button = event ? event.target : document.querySelector('[onclick="loadSampleData(event)"]');
        const originalText = button ? button.innerHTML : '';
        if (button) {
            button.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Loading...';
            button.disabled = true;
        }
        
        // First setup sample data
        const setupResponse = await fetch(`${API_BASE}/api/setup-data`, {
            method: 'POST'
        });
        
        if (!setupResponse.ok) {
            throw new Error('Failed to setup sample data');
        }
        
        // Then run vector processing demo
        const processResponse = await fetch(`${API_BASE}/api/demo/vector`, {
            method: 'POST'
        });
        
        if (!processResponse.ok) {
            throw new Error('Failed to process sample data');
        }
        
        // Reload available layers
        await loadAvailableLayers();
        
        alert('Sample data loaded and processed successfully!');
        
    } catch (error) {
        console.error('Error loading sample data:', error);
        alert(`Error loading sample data: ${error.message}`);
    } finally {
        const button = event ? event.target : document.querySelector('[onclick="loadSampleData(event)"]');
        if (button) {
            button.innerHTML = '<i class="fas fa-download"></i> Load Sample Data';
            button.disabled = false;
        }
    }
}

/**
 * Fit map to Europe bounds
 */
function fitToEurope() {
    const europeBounds = L.latLngBounds(
        L.latLng(35.0, -10.0), // Southwest
        L.latLng(70.0, 40.0)   // Northeast
    );
    map.fitBounds(europeBounds);
}

/**
 * Toggle layer control visibility
 */
function toggleLayerControl() {
    const layerControl = document.querySelector('.layer-control');
    if (layerControl.style.display === 'none') {
        layerControl.style.display = 'block';
    } else {
        layerControl.style.display = 'none';
    }
}

/**
 * Clear all layers from map
 */
function clearMap() {
    if (confirm('Are you sure you want to clear all layers?')) {
        Object.keys(featureGroups).forEach(name => {
            removeLayer(name);
        });
        
        document.getElementById('featureInfo').innerHTML = 
            '<p class="text-muted mb-0">Click on map features to view information</p>';
        
        console.log('Map cleared');
    }
}

/**
 * Change base map
 */
function changeBasemap() {
    const select = document.getElementById('basemapSelect');
    const selectedBasemap = select.value;
    
    // Remove current base layer
    map.eachLayer(function(layer) {
        if (baseMaps[layer.options.attribution] || layer.options.attribution) {
            map.removeLayer(layer);
        }
    });
    
    // Add new base layer
    switch(selectedBasemap) {
        case 'osm':
            baseMaps['OpenStreetMap'].addTo(map);
            break;
        case 'satellite':
            baseMaps['Satellite'].addTo(map);
            break;
        case 'terrain':
            baseMaps['Terrain'].addTo(map);
            break;
        case 'cartodb':
            baseMaps['CartoDB Light'].addTo(map);
            break;
    }
}

/**
 * Check system status
 */
async function checkSystemStatus() {
    const statusPanel = document.getElementById('statusPanel');
    
    // Check API connection
    try {
        const response = await fetch(`${API_BASE}/api/health`);
        if (response.ok) {
            updateStatusIndicator(statusPanel, 0, 'success', 'API connection: OK');
        } else {
            updateStatusIndicator(statusPanel, 0, 'error', 'API connection: Error');
        }
    } catch (error) {
        updateStatusIndicator(statusPanel, 0, 'error', 'API connection: Failed');
    }
    
    // Check GeoServer connection
    try {
        const response = await fetch(`${API_BASE}/api/geoserver/workspaces`);
        if (response.ok) {
            updateStatusIndicator(statusPanel, 1, 'success', 'GeoServer: Connected');
        } else {
            updateStatusIndicator(statusPanel, 1, 'error', 'GeoServer: Error');
        }
    } catch (error) {
        updateStatusIndicator(statusPanel, 1, 'error', 'GeoServer: Not available');
    }
}

/**
 * Update status indicator
 */
function updateStatusIndicator(panel, index, status, text) {
    const indicators = panel.querySelectorAll('.d-flex');
    if (indicators[index]) {
        const indicator = indicators[index].querySelector('.status-indicator');
        const textElement = indicators[index].querySelector('small');
        
        indicator.className = `status-indicator status-${status}`;
        textElement.textContent = text;
    }
}

/**
 * Show about modal
 */
function showAbout() {
    const modal = new bootstrap.Modal(document.getElementById('aboutModal'));
    modal.show();
}

/**
 * Show buffer tool modal
 */
function showBufferTool() {
    const modal = new bootstrap.Modal(document.getElementById('processingModal'));
    document.getElementById('processingModalTitle').innerHTML = 
        '<i class="fas fa-circle"></i> Buffer Analysis';
    
    document.getElementById('processingModalBody').innerHTML = `
        <div class="mb-3">
            <label class="form-label">Select Layer:</label>
            <select class="form-select" id="bufferLayerSelect">
                <option value="">Choose a layer...</option>
                ${Object.keys(featureGroups).map(name => 
                    `<option value="${name}">${name}</option>`
                ).join('')}
            </select>
        </div>
        <div class="mb-3">
            <label class="form-label">Buffer Distance (meters):</label>
            <input type="number" class="form-control" id="bufferDistance" value="1000" min="1">
        </div>
    `;
    
    document.getElementById('processBtn').onclick = processBuffer;
    modal.show();
}

/**
 * Show clip tool modal
 */
function showClipTool() {
    const modal = new bootstrap.Modal(document.getElementById('processingModal'));
    document.getElementById('processingModalTitle').innerHTML = 
        '<i class="fas fa-cut"></i> Clip Features';
    
    document.getElementById('processingModalBody').innerHTML = `
        <div class="mb-3">
            <label class="form-label">Input Layer:</label>
            <select class="form-select" id="clipInputSelect">
                <option value="">Choose input layer...</option>
                ${Object.keys(featureGroups).map(name => 
                    `<option value="${name}">${name}</option>`
                ).join('')}
            </select>
        </div>
        <div class="mb-3">
            <label class="form-label">Clip Boundary:</label>
            <select class="form-select" id="clipBoundarySelect">
                <option value="">Choose boundary layer...</option>
                ${Object.keys(featureGroups).map(name => 
                    `<option value="${name}">${name}</option>`
                ).join('')}
            </select>
        </div>
    `;
    
    document.getElementById('processBtn').onclick = processClip;
    modal.show();
}

/**
 * Show statistics tool modal
 */
function showStatsTool() {
    alert('Statistics tool coming soon!');
}

/**
 * Export data
 */
function exportData() {
    if (Object.keys(featureGroups).length === 0) {
        alert('No layers available for export');
        return;
    }
    
    const layerName = prompt('Enter layer name to export:', Object.keys(featureGroups)[0]);
    if (layerName && featureGroups[layerName]) {
        // Create download link for the layer
        const fileName = `${layerName}.geojson`;
        window.open(`${API_BASE}/api/files/${fileName}`, '_blank');
    }
}

/**
 * Process buffer operation
 */
async function processBuffer() {
    const layerName = document.getElementById('bufferLayerSelect').value;
    const distance = document.getElementById('bufferDistance').value;
    
    if (!layerName || !distance) {
        alert('Please select a layer and enter buffer distance');
        return;
    }
    
    try {
        const response = await fetch(`${API_BASE}/api/vector/buffer`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                input_file: `${layerName}.geojson`,
                distance: parseFloat(distance),
                output_file: `${layerName}_buffer_${distance}m.geojson`
            })
        });
        
        if (response.ok) {
            const result = await response.json();
            alert('Buffer analysis completed successfully!');
            
            // Reload layers to show the new buffered layer
            await loadAvailableLayers();
            
            // Close modal
            bootstrap.Modal.getInstance(document.getElementById('processingModal')).hide();
        } else {
            throw new Error('Buffer processing failed');
        }
    } catch (error) {
        console.error('Error processing buffer:', error);
        alert(`Error processing buffer: ${error.message}`);
    }
}

/**
 * Process clip operation
 */
async function processClip() {
    const inputLayer = document.getElementById('clipInputSelect').value;
    const boundaryLayer = document.getElementById('clipBoundarySelect').value;
    
    if (!inputLayer || !boundaryLayer) {
        alert('Please select both input and boundary layers');
        return;
    }
    
    try {
        const response = await fetch(`${API_BASE}/api/vector/clip`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                input_file: `${inputLayer}.geojson`,
                clip_file: `${boundaryLayer}.geojson`,
                output_file: `${inputLayer}_clipped_by_${boundaryLayer}.geojson`
            })
        });
        
        if (response.ok) {
            const result = await response.json();
            alert('Clip operation completed successfully!');
            
            // Reload layers to show the new clipped layer
            await loadAvailableLayers();
            
            // Close modal
            bootstrap.Modal.getInstance(document.getElementById('processingModal')).hide();
        } else {
            throw new Error('Clip processing failed');
        }
    } catch (error) {
        console.error('Error processing clip:', error);
        alert(`Error processing clip: ${error.message}`);
    }
}

// Add health check endpoint for API status
window.addEventListener('load', function() {
    // Add a simple health check endpoint to the API service
    // This will be handled by the FastAPI backend
});