import json
import requests
from pathlib import Path

OPENEMR_BASE_URL = "https://in-info-web20.luddy.indianapolis.iu.edu/apis/default/fhir"
PRIMARY_CARE_BASE_URL = "http://159.203.105.138:8080/fhir"


def load_token():
    token_path = Path(__file__).resolve().parent.parent / "src" / "data" / "access_token.json"
    with open(token_path) as f:
        return json.load(f)["access_token"]


def get_openemr_headers():
    return {
        "Accept": "application/fhir+json",
        "Authorization": f"Bearer {load_token()}"
    }


def get_primary_headers():
    return {
        "Accept": "application/fhir+json",
        "Content-Type": "application/fhir+json"
    }


def get_procedures(patient_id):
    url = f"{OPENEMR_BASE_URL}/Procedure?patient={patient_id}"
    res = requests.get(url, headers=get_openemr_headers(), timeout=30)
    return res.status_code, res.json()


def find_procedure(proc_data):
    for entry in proc_data.get("entry", []):
        proc = entry.get("resource", {})
        for coding in proc.get("code", {}).get("coding", []):
            if coding.get("code") == "73761001":
                return proc
    return None


def build_procedure(patient_id):
    return {
        "resourceType": "Procedure",

        "identifier": [
            {
                "system": "urn:uuid",
                "value": "proc-002"
            }
        ],

        "status": "completed",

        "code": {
            "coding": [
                {
                    "system": "http://snomed.info/sct",
                    "code": "73761001",
                    "display": "Colonoscopy"
                }
            ],
            "text": "Colonoscopy"
        },

        "subject": {
            "reference": f"Patient/{patient_id}"
        },

        "performer": [
            {
                "actor": {
                    "reference": "Practitioner/8"
                }
            }
        ],

        "performedDateTime": "2026-04-20T12:00:00-04:00",

        "followUp": [
            {
                "text": "Routine follow-up in 2 weeks"
            }
        ],

        "note": [
            {
                "text": "Routine colonoscopy. No abnormalities detected. Procedure completed successfully."
            }
        ]
    }


def create_procedure(resource):
    url = f"{PRIMARY_CARE_BASE_URL}/Procedure"
    res = requests.post(url, headers=get_primary_headers(), json=resource, timeout=60)
    try:
        return res.status_code, res.json()
    except:
        return res.status_code, res.text


if __name__ == "__main__":

    openemr_patient_id = "9d0432ce-07ad-42c4-953b-e448fd17d685"
    primary_patient_id = "348"

    status_code, proc_data = get_procedures(openemr_patient_id)

    if status_code != 200:
        print("OpenEMR fetch failed (check token)")
        exit()

    existing_proc = find_procedure(proc_data)

    if existing_proc:
        print("Colonoscopy exists in OpenEMR")
    else:
        print("No Colonoscopy found in OpenEMR")

    procedure = build_procedure(primary_patient_id)

    print("\nProcedure Created \n")
    print("Patient ID:", primary_patient_id)
    print("Procedure: Colonoscopy")
    print("Status: Completed")
    print("Performer: Practitioner/8")
    print("Follow-up: Routine follow-up in 2 weeks")
    print("Note: Routine colonoscopy, no abnormalities")

    print("\nJSON Resource\n")
    print(json.dumps(procedure, indent=2))

    status, response = create_procedure(procedure)

    print("\n Server Response ")
    print("Status:", status)
    print("Procedure ID:", response.get("id"))

