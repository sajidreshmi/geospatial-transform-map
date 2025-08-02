#!/usr/bin/env python3
"""
Startup script for the EU Geospatial Data Processing Platform

This script starts the FastAPI web service and provides options to:
- Setup sample data
- Run processing demonstrations
- Start the web interface
"""

import argparse
import subprocess
import sys
import time
from pathlib import Path

# Add src to Python path
project_root = Path(__file__).parent
src_path = project_root / "src"
sys.path.insert(0, str(src_path))

def check_dependencies():
    """Check if required dependencies are installed."""
    required_packages = [
        'fastapi', 'uvicorn', 'geopandas', 'rasterio', 
        'requests', 'folium', 'matplotlib'
    ]
    
    missing_packages = []
    
    for package in required_packages:
        try:
            __import__(package)
        except ImportError:
            missing_packages.append(package)
    
    if missing_packages:
        print("❌ Missing required packages:")
        for package in missing_packages:
            print(f"   - {package}")
        print("\n📦 Please install missing packages with:")
        print(f"   pip install {' '.join(missing_packages)}")
        print("\n   Or install all requirements with:")
        print("   pip install -r requirements.txt")
        return False
    
    print("✅ All required dependencies are installed")
    return True

def setup_directories():
    """Ensure all required directories exist."""
    directories = [
        project_root / "data" / "raw",
        project_root / "data" / "processed", 
        project_root / "data" / "sample",
        project_root / "logs",
        project_root / "temp"
    ]
    
    for directory in directories:
        directory.mkdir(parents=True, exist_ok=True)
        print(f"📁 Directory ready: {directory}")

def run_setup():
    """Run initial data setup."""
    print("\n🔄 Setting up sample data...")
    try:
        # Import and run setup
        from src.main import GeospatialPipeline
        
        pipeline = GeospatialPipeline()
        results = pipeline.setup_sample_data()
        
        if results.get('errors'):
            print("⚠️  Setup completed with some errors:")
            for error in results['errors']:
                print(f"   - {error}")
        else:
            print("✅ Sample data setup completed successfully")
        
        return True
        
    except Exception as e:
        print(f"❌ Error during setup: {e}")
        return False

def run_demo():
    """Run processing demonstrations."""
    print("\n🔄 Running processing demonstrations...")
    try:
        from src.main import GeospatialPipeline
        
        pipeline = GeospatialPipeline()
        
        # Run vector processing demo
        print("   📊 Running vector processing demo...")
        vector_results = pipeline.demonstrate_vector_processing()
        
        if vector_results.get('errors'):
            print("   ⚠️  Vector demo completed with errors")
        else:
            print(f"   ✅ Vector demo completed: {len(vector_results.get('operations', []))} operations")
        
        # Run GeoServer demo if available
        print("   🌐 Running GeoServer demo...")
        geoserver_results = pipeline.demonstrate_geoserver_publishing()
        
        if geoserver_results.get('errors'):
            print("   ⚠️  GeoServer demo completed with errors (this is normal if GeoServer is not running)")
        else:
            print(f"   ✅ GeoServer demo completed: {len(geoserver_results.get('operations', []))} operations")
        
        return True
        
    except Exception as e:
        print(f"❌ Error during demo: {e}")
        return False

def start_server(host="127.0.0.1", port=8000, reload=True):
    """Start the FastAPI server."""
    print(f"\n🚀 Starting web server at http://{host}:{port}")
    print("   📍 Map viewer will be available at: http://127.0.0.1:8000/map")
    print("   📚 API documentation at: http://127.0.0.1:8000/docs")
    print("\n   Press Ctrl+C to stop the server\n")
    
    try:
        # Change to src directory to run the API
        import os
        os.chdir(src_path)
        
        # Start uvicorn server
        cmd = [
            sys.executable, "-m", "uvicorn", 
            "services.api:app",
            "--host", host,
            "--port", str(port)
        ]
        
        if reload:
            cmd.append("--reload")
        
        subprocess.run(cmd)
        
    except KeyboardInterrupt:
        print("\n👋 Server stopped")
    except Exception as e:
        print(f"❌ Error starting server: {e}")

def main():
    """Main function with command line interface."""
    parser = argparse.ArgumentParser(
        description="EU Geospatial Data Processing Platform",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python run_server.py                    # Full setup and start server
  python run_server.py --setup-only       # Only setup data
  python run_server.py --demo-only        # Only run demos
  python run_server.py --server-only      # Only start server
  python run_server.py --port 8080        # Start on different port
        """
    )
    
    parser.add_argument(
        '--setup-only',
        action='store_true',
        help='Only setup sample data, do not start server'
    )
    
    parser.add_argument(
        '--demo-only',
        action='store_true',
        help='Only run processing demos, do not start server'
    )
    
    parser.add_argument(
        '--server-only',
        action='store_true',
        help='Only start server, skip setup and demos'
    )
    
    parser.add_argument(
        '--skip-setup',
        action='store_true',
        help='Skip data setup and demos, only start server'
    )
    
    parser.add_argument(
        '--host',
        default='127.0.0.1',
        help='Host to bind the server to (default: 127.0.0.1)'
    )
    
    parser.add_argument(
        '--port',
        type=int,
        default=8000,
        help='Port to bind the server to (default: 8000)'
    )
    
    parser.add_argument(
        '--no-reload',
        action='store_true',
        help='Disable auto-reload in development mode'
    )
    
    args = parser.parse_args()
    
    print("🌍 EU Geospatial Data Processing Platform")
    print("=" * 50)
    
    # Check dependencies
    if not check_dependencies():
        sys.exit(1)
    
    # Setup directories
    setup_directories()
    
    # Handle different run modes
    if args.setup_only:
        success = run_setup()
        sys.exit(0 if success else 1)
    
    elif args.demo_only:
        success = run_demo()
        sys.exit(0 if success else 1)
    
    elif args.server_only or args.skip_setup:
        start_server(args.host, args.port, not args.no_reload)
    
    else:
        # Full setup: setup data, run demos, then start server
        print("\n🔧 Running full setup...")
        
        # Setup sample data
        setup_success = run_setup()
        if not setup_success:
            print("⚠️  Setup failed, but continuing...")
        
        # Run demos
        demo_success = run_demo()
        if not demo_success:
            print("⚠️  Demos failed, but continuing...")
        
        # Start server
        print("\n" + "="*50)
        start_server(args.host, args.port, not args.no_reload)

if __name__ == "__main__":
    main()