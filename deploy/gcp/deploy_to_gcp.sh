#!/bin/bash
# Quick deployment script for GCP
# This script helps you deploy the BraTS training pipeline to Google Cloud Platform

set -e  # Exit on error

# Run from the repo root (this file lives in deploy/gcp/)
cd "$(dirname "$0")/../.."

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${GREEN}========================================${NC}"
echo -e "${GREEN}BraTS MRI GCP Deployment Script${NC}"
echo -e "${GREEN}========================================${NC}\n"

# Check if gcloud is installed
if ! command -v gcloud &> /dev/null; then
    echo -e "${RED}Error: gcloud CLI not found. Please install it first.${NC}"
    echo "Visit: https://cloud.google.com/sdk/docs/install"
    exit 1
fi

# Get project ID
echo -e "${YELLOW}Enter your GCP project ID:${NC}"
read -r PROJECT_ID

if [ -z "$PROJECT_ID" ]; then
    echo -e "${RED}Error: Project ID cannot be empty${NC}"
    exit 1
fi

# Set project
gcloud config set project "$PROJECT_ID"

echo -e "\n${GREEN}✓ Project set to: $PROJECT_ID${NC}\n"

# Menu
echo "What would you like to do?"
echo "1. Build and push Docker image to GCR"
echo "2. Create GCP VM for training"
echo "3. Submit Vertex AI training job"
echo "4. Submit Vertex AI Vizier (hyperparameter tuning) job"
echo "5. Upload data to GCS bucket"
echo "6. Exit"
echo ""
echo -n "Enter choice [1-6]: "
read -r choice

case $choice in
    1)
        echo -e "\n${YELLOW}Building Docker image...${NC}"
        docker build -f deploy/gcp/Dockerfile.vertex -t "gcr.io/$PROJECT_ID/brats-training:latest" .

        echo -e "\n${YELLOW}Pushing to Google Container Registry...${NC}"
        docker push "gcr.io/$PROJECT_ID/brats-training:latest"

        echo -e "\n${GREEN}✓ Docker image pushed successfully!${NC}"
        echo -e "Image: gcr.io/$PROJECT_ID/brats-training:latest"
        ;;

    2)
        echo -e "\n${YELLOW}Creating GCP VM with GPU...${NC}"
        echo -n "Enter VM name (default: brats-training-vm): "
        read -r VM_NAME
        VM_NAME=${VM_NAME:-brats-training-vm}

        echo -n "Enter zone (default: us-central1-a): "
        read -r ZONE
        ZONE=${ZONE:-us-central1-a}

        echo -n "Use preemptible VM for 60-80% cost savings? (y/N): "
        read -r USE_PREEMPTIBLE

        PREEMPT_FLAG=""
        if [[ "$USE_PREEMPTIBLE" =~ ^[Yy]$ ]]; then
            PREEMPT_FLAG="--preemptible"
        fi

        gcloud compute instances create "$VM_NAME" \
            --zone="$ZONE" \
            --machine-type=n1-standard-8 \
            --accelerator=type=nvidia-tesla-v100,count=1 \
            --boot-disk-size=100GB \
            --image-family=pytorch-latest-gpu \
            --image-project=deeplearning-platform-release \
            --local-ssd=interface=NVME \
            --maintenance-policy=TERMINATE \
            --scopes=https://www.googleapis.com/auth/cloud-platform \
            $PREEMPT_FLAG

        echo -e "\n${GREEN}✓ VM created successfully!${NC}"
        echo -e "\nTo SSH into the VM:"
        echo -e "  gcloud compute ssh $VM_NAME --zone=$ZONE"
        echo -e "\nThen run training:"
        echo -e "  cd /path/to/Hitbase-MRI"
        echo -e "  python code/train.py --gcp --config aug"
        ;;

    3)
        echo -e "\n${YELLOW}Submitting Vertex AI training job...${NC}"

        JOB_NAME="brats-training-$(date +%Y%m%d-%H%M%S)"

        gcloud ai custom-jobs create \
            --region=us-central1 \
            --display-name="$JOB_NAME" \
            --worker-pool-spec="machine-type=n1-standard-8,accelerator-type=NVIDIA_TESLA_V100,accelerator-count=1,container-image-uri=gcr.io/$PROJECT_ID/brats-training:latest"

        echo -e "\n${GREEN}✓ Training job submitted!${NC}"
        echo -e "\nMonitor job in console:"
        echo -e "  https://console.cloud.google.com/vertex-ai/training/custom-jobs"
        echo -e "\nOr stream logs:"
        echo -e "  gcloud ai custom-jobs stream-logs $JOB_NAME --region=us-central1"
        ;;

    4)
        echo -e "\n${YELLOW}Submitting Vertex AI Vizier hyperparameter tuning job...${NC}"

        # Update config file with project ID
        sed "s/{PROJECT_ID}/$PROJECT_ID/g" deploy/gcp/vertex_ai_config.yaml > vertex_ai_config_temp.yaml

        JOB_NAME="brats-hpo-$(date +%Y%m%d)"

        gcloud ai hp-tuning-jobs create \
            --region=us-central1 \
            --config=vertex_ai_config_temp.yaml \
            --display-name="$JOB_NAME"

        rm vertex_ai_config_temp.yaml

        echo -e "\n${GREEN}✓ Hyperparameter tuning job submitted!${NC}"
        echo -e "\nMonitor trials in console:"
        echo -e "  https://console.cloud.google.com/vertex-ai/training/hyperparameter-tuning-jobs"
        ;;

    5)
        echo -e "\n${YELLOW}Uploading data to GCS...${NC}"
        echo -n "Enter GCS bucket name (default: brats-data): "
        read -r BUCKET_NAME
        BUCKET_NAME=${BUCKET_NAME:-brats-data}

        echo -n "Enter local data directory (e.g., ../data/training_data1_v2): "
        read -r DATA_DIR

        if [ ! -d "$DATA_DIR" ]; then
            echo -e "${RED}Error: Directory not found: $DATA_DIR${NC}"
            exit 1
        fi

        # Create bucket if doesn't exist
        gsutil mb -p "$PROJECT_ID" -l us-central1 "gs://$BUCKET_NAME" 2>/dev/null || true

        echo -e "\n${YELLOW}Uploading to gs://$BUCKET_NAME/training/${NC}"
        gsutil -m cp -r "$DATA_DIR"/* "gs://$BUCKET_NAME/training/"

        echo -e "\n${GREEN}✓ Data uploaded successfully!${NC}"
        echo -e "\nVerify upload:"
        echo -e "  gsutil ls gs://$BUCKET_NAME/training/"
        ;;

    6)
        echo -e "\n${GREEN}Exiting...${NC}"
        exit 0
        ;;

    *)
        echo -e "\n${RED}Invalid choice. Exiting.${NC}"
        exit 1
        ;;
esac

echo -e "\n${GREEN}========================================${NC}"
echo -e "${GREEN}Done!${NC}"
echo -e "${GREEN}========================================${NC}\n"
