import requests

ORTHANC_URL = "http://localhost:8042"

def wipe_orthanc():
    print(f"Connecting to Orthanc at {ORTHANC_URL}...")
    
    try:
        # Get all patients
        resp = requests.get(f"{ORTHANC_URL}/patients")
        resp.raise_for_status()
        patients = resp.json()
        
        if not patients:
            print("Orthanc is already empty.")
            return

        print(f"Found {len(patients)} patients. Deleting...")
        
        for patient_id in patients:
            # Delete the patient (cascades to all studies/series/instances)
            requests.delete(f"{ORTHANC_URL}/patients/{patient_id}")
            print(f"  Deleted patient UUID: {patient_id}")
            
        print("✓ Orthanc has been completely wiped.")
        
    except Exception as e:
        print(f"Error: {e}")
        print("Make sure Orthanc is running!")

if __name__ == "__main__":
    wipe_orthanc()