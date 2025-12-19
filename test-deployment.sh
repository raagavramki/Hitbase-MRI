#!/bin/bash

# Quick test script for GCP deployment
# Run this after Cloud Build completes

URL="https://hitbase-mri-deployment-PROJECT_NUMBER.us-central1.run.app"

echo "================================"
echo "Testing Hitbase MRI Deployment"
echo "================================"
echo ""

# Test 1: Root URL (should serve React app)
echo "✓ Test 1: Root URL (React app)"
curl -s -o /dev/null -w "  Status: %{http_code}\n" "$URL/"

# Test 2: Health check
echo ""
echo "✓ Test 2: Health check"
curl -s "$URL/health" | python -m json.tool | head -10

# Test 3: Patient API
echo ""
echo "✓ Test 3: Patient API (training)"
curl -s "$URL/api/patients?split=training" | python -m json.tool | head -10

# Test 4: Assets
echo ""
echo "✓ Test 4: React assets"
curl -s -o /dev/null -w "  CSS: %{http_code}\n" "$URL/assets/index-DLtIUrPb.css"
curl -s -o /dev/null -w "  JS:  %{http_code}\n" "$URL/assets/index-jlmgD2yK.js"

# Test 5: Logo
echo ""
echo "✓ Test 5: Logo file"
curl -s -o /dev/null -w "  Status: %{http_code}\n" "$URL/logo.jpg"

echo ""
echo "================================"
echo "Open in browser:"
echo "$URL"
echo "================================"
