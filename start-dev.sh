#!/bin/bash

echo "🚀 Starting BraTS DICOM Viewer in development mode..."

# Function to kill background processes on exit
cleanup() {
    echo "🛑 Stopping development servers..."
    kill $BACKEND_PID $FRONTEND_PID 2>/dev/null
    exit
}

trap cleanup SIGINT SIGTERM

# Start backend
echo "🐍 Starting FastAPI backend..."
cd api
python main.py &
BACKEND_PID=$!
cd ..

# Wait a moment for backend to start
sleep 3

# Start frontend
echo "⚛️  Starting React frontend..."
cd frontend
npm run dev &
FRONTEND_PID=$!
cd ..

echo "✅ Development servers started!"
echo ""
echo "📊 Services:"
echo "- React Dev Server:      http://localhost:3000"
echo "- FastAPI Backend:       http://localhost:8000"
echo "- Orthanc PACS:          http://localhost:8042"
echo "- OHIF Viewer:           http://localhost:3010"
echo ""
echo "Press Ctrl+C to stop all servers"

# Wait for processes
wait $BACKEND_PID $FRONTEND_PID