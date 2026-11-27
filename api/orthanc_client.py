"""
Orthanc Client - Interface to Orthanc PACS server

Handles:
- Uploading DICOM files to Orthanc
- Querying studies and series
- Checking if data already exists
"""

import os
import requests

class OrthancClient:
    """Simple client for Orthanc PACS server interaction"""

    def __init__(self, base_url: str = "http://localhost:8042"):
        """
        Initialize Orthanc client.

        Args:
            base_url: Base URL of Orthanc server (default: http://localhost:8042)
        """
        self.base_url = base_url.rstrip('/')
        self.dicomweb_url = f"{self.base_url}/dicom-web"

    def upload_dicom_file(self, filepath: str) -> dict:
        """
        Upload a single DICOM file to Orthanc.

        Args:
            filepath: Path to DICOM file

        Returns:
            Response from Orthanc with instance details
        """
        with open(filepath, 'rb') as f:
            files = {'file': f}

            response = requests.post(
                f"{self.base_url}/instances",
                files=files,
                timeout=30,
            )

            try:
                response.raise_for_status()
                if not response.content:
                    return {"status": "success", "detail": "No content returned (likely duplicate or already exists)"}
                
                return response.json()
            
            except requests.exceptions.JSONDecodeError:
                if response.status_code == 200:
                    return {"status": "success", "detail": "Non-JSON success response"}
                raise Exception(f"Invalid JSON response: {response.text}")
            except Exception as e:
                # Print actual server response for debugging
                print(f"\n!!! FAILED Upload: {filepath}")
                print(f"HTTP Status: {response.status_code}")
                print(f"Orthanc Response Text: {response.text}") 
                raise e

    def upload_dicom_directory(self, directory: str) -> dict:
        """
        Upload all DICOM files from a directory to Orthanc.

        Args:
            directory: Path to directory containing DICOM files

        Returns:
            Dictionary with upload statistics
        """
        uploaded = 0
        errors = 0
        error_details = []

        dcm_files = [f for f in os.listdir(directory) if f.endswith('.dcm')]

        print(f"Uploading {len(dcm_files)} DICOM files to Orthanc...")

        for filename in dcm_files:
            filepath = os.path.join(directory, filename)
            try:
                self.upload_dicom_file(filepath)
                uploaded += 1
                if uploaded % 100 == 0:
                    print(f"  Progress: {uploaded}/{len(dcm_files)} uploaded...")
            except Exception as e:
                errors += 1
                error_msg = str(e)
                # Only print first few errors to avoid spam
                if errors <= 3:
                    print(f"  Error uploading {filename}: {error_msg}")
                error_details.append({"file": filename, "error": error_msg})

        if errors > 3:
            print(f"  ... and {errors - 3} more errors (check logs)")

        print(f"✓ Upload complete: {uploaded} successful, {errors} errors")

        return {
            "uploaded": uploaded,
            "errors": errors,
            "total": len(dcm_files),
            "error_details": error_details[:10]  # Return first 10 errors
        }

    def study_exists(self, study_uid: str) -> bool:
        """
        Check if a study with given DICOM StudyInstanceUID exists in Orthanc.
        """
        try:
            r = requests.get(
                f"{self.dicomweb_url}/studies",
                params={"StudyInstanceUID": study_uid},
                timeout=5,
            )
            r.raise_for_status()
            studies = r.json()
            return len(studies) > 0
        except Exception as e:
            print(f"Error checking study {study_uid}: {e}")
            return False

    def get_studies_for_patient(self, patient_id: str) -> list[dict]:
        """
        Query studies for a specific patient ID via DICOMweb QIDO-RS.

        Args:
            patient_id: Patient ID to query

        Returns:
            List of study metadata dictionaries
        """
        try:
            response = requests.get(
                f"{self.dicomweb_url}/studies",
                params={"PatientID": patient_id}
            )
            response.raise_for_status()
            return response.json()
        except Exception as e:
            print(f"Error querying patient {patient_id}: {e}")
            return []

    def get_all_patients(self) -> list[str]:
        """
        Get list of all patient IDs in Orthanc.

        Returns:
            List of patient IDs
        """
        try:
            response = requests.get(f"{self.base_url}/patients")
            response.raise_for_status()
            patient_ids = []

            for patient_uuid in response.json():
                patient_info = requests.get(f"{self.base_url}/patients/{patient_uuid}")
                patient_info.raise_for_status()
                patient_data = patient_info.json()
                if 'MainDicomTags' in patient_data:
                    patient_id = patient_data['MainDicomTags'].get('PatientID', '')
                    if patient_id:
                        patient_ids.append(patient_id)

            return patient_ids
        except Exception as e:
            print(f"Error fetching patients: {e}")
            return []

    def delete_study(self, study_uid: str) -> bool:
        """
        Delete a study from Orthanc, identified by its DICOM StudyInstanceUID.

        Orthanc addresses resources by its own identifiers, so the UID is looked up
        first.

        Args:
            study_uid: Study Instance UID to delete

        Returns:
            True if a matching study was deleted, False otherwise
        """
        try:
            lookup = requests.post(
                f"{self.base_url}/tools/find",
                json={"Level": "Study", "Query": {"StudyInstanceUID": study_uid}},
                timeout=10,
            )
            lookup.raise_for_status()
            orthanc_ids = lookup.json()
            for orthanc_id in orthanc_ids:
                response = requests.delete(
                    f"{self.base_url}/studies/{orthanc_id}", timeout=60
                )
                response.raise_for_status()
            return len(orthanc_ids) > 0
        except Exception as e:
            print(f"Error deleting study {study_uid}: {e}")
            return False

    def health_check(self) -> bool:
        """
        Check if Orthanc server is reachable.

        Returns:
            True if server is healthy, False otherwise
        """
        try:
            response = requests.get(f"{self.base_url}/system")
            return response.status_code == 200
        except:
            return False
