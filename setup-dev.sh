#!/bin/bash

echo "🚀 Setting up BraTS DICOM Viewer development environment..."

# Check if Node.js is installed
if ! command -v node &> /dev/null; then
    echo "❌ Node.js is not installed. Please install Node.js 18+ first."
    exit 1
fi

# Check if Python is installed
if ! command -v python3 &> /dev/null; then
    echo "❌ Python 3 is not installed. Please install Python 3.8+ first."
    exit 1
fi

# Setup frontend
echo "📦 Installing frontend dependencies..."
cd frontend
npm install
cd ..

# Setup backend
echo "🐍 Installing backend dependencies..."
cd api
pip install -r requirements.txt
cd ..

# Start PACS bridge
echo "🏥 Starting PACS bridge (Orthanc + OHIF)..."
cd pacs-bridge
docker-compose up -d
cd ..

echo "✅ Development environment setup complete!"
echo ""
echo "🎯 Next steps:"
echo "1. Start the backend:    cd api && python main.py"
echo "2. Start the frontend:   cd frontend && npm run dev"
echo "3. Open browser:         http://localhost:3000"
echo ""
echo "📊 Services:"
echo "- React Dev Server:      http://localhost:3000"
echo "- FastAPI Backend:       http://localhost:8000"
echo "- Orthanc PACS:          http://localhost:8042"
echo "- OHIF Viewer:           http://localhost:3010"