# Task 4
import json
import requests
from datetime import datetime, timezone
from pathlib import Path

OPENEMR_BASE_URL = "https://in-info-web20.luddy.indianapolis.iu.edu/apis/default/fhir"
PRIMARY_CARE_BASE_URL = "http://159.203.105.138:8080/fhir"

DENTAL_PROCEDURE_PROFILE = "https://dentalinformatics.online/B581/StructureDefinition/procedure-profile"

TASK1_OUTPUT_FILES = [
    Path(__file__).resolve().parent.parent / "data" / "task1_parent_output.txt",
    Path(__file__).resolve().parent.parent / "src" / "data" / "new_primary_care_patient_id.txt",
]


def load_token():
    token_path = Path(__file__).resolve().parent.parent / "src" / "data" / "access_token.json"
    with open(token_path) as f:
        return json.load(f)["access_token"]


def load_task1_ids():
    ids = {}
    for output_file in TASK1_OUTPUT_FILES:
        if not output_file.exists():
            continue
        with open(output_file) as f:
            for line in f:
                if "=" in line:
                    key, value = line.strip().split("=", 1)
                    ids[key] = value.strip().strip('"').strip("'")
        if ids.get("openemr_patient_id") and ids.get("primary_patient_id"):
            return ids["openemr_patient_id"], ids["primary_patient_id"]
    raise FileNotFoundError(
        "Task 1 patient IDs not found. Run task1/task1_parent.py first."
    )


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
    # fetch procedures
    for url in [
        f"{OPENEMR_BASE_URL}/Procedure?patient={patient_id}&_count=100",
        f"{OPENEMR_BASE_URL}/Procedure?subject=Patient/{patient_id}&_count=100",
    ]:
        print(f"  Trying: {url}")
        try:
            res = requests.get(url, headers=get_openemr_headers(), timeout=30)
            print(f"  Status: {res.status_code}")
            bundle = res.json()
            entries = bundle.get("entry", [])
            print(f"  Entries: {len(entries)}")
            if entries:
                return bundle
        except Exception as e:
            print(f"  Error: {e}")
    return None


def find_first_procedure(proc_data):
    # first procedure
    if not isinstance(proc_data, dict):
        return None
    entries = proc_data.get("entry", [])
    if entries:
        return entries[0].get("resource")
    return None


def extract_procedure_details(proc):
    # extract details
    if not proc:
        return None

    coding = proc.get("code", {}).get("coding", [{}])[0]
    snomed_code = coding.get("code", "")
    snomed_display = coding.get("display", "")
    performed = proc.get("performedDateTime") or proc.get("performedPeriod", {}).get("start")
    performer = None
    perf_list = proc.get("performer", [])
    if perf_list:
        performer = perf_list[0].get("actor")
    recorder = proc.get("recorder")
    notes = proc.get("note", [])
    note_text = notes[0].get("text", "") if notes else None

    return {
        "snomed_code": snomed_code,
        "snomed_display": snomed_display,
        "performed": performed,
        "performer": performer,
        "recorder": recorder,
        "note": note_text,
    }


def build_procedure(patient_id, extracted=None):
    # build procedure
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+00:00")

    if extracted and extracted.get("snomed_code"):
        snomed_code = extracted["snomed_code"]
        snomed_display = extracted["snomed_display"]
        performed_dt = extracted["performed"] or now
        performer_ref = extracted.get("performer") or {"reference": "Practitioner/8"}
        recorder_ref = extracted.get("recorder") or {"reference": "Practitioner/8"}
        note_text = extracted.get("note") or f"Procedure fetched from OpenEMR: {snomed_display}."
    else:
        # default clavicle X-ray
        snomed_code = "423827005"
        snomed_display = "Endoscopy"
        performed_dt = now
        performer_ref = {"reference": "Practitioner/8"}
        recorder_ref = {"reference": "Practitioner/8"}
        note_text = "Endoscopy performed. No abnormalities detected. Procedure completed successfully."

    resource = {
        "resourceType": "Procedure",
        "meta": {
            "profile": [DENTAL_PROCEDURE_PROFILE]
        },
        "identifier": [
            {
                "system": "urn:uuid",
                "value": "proc-001"
            }
        ],
        "status": "completed",
        "code": {
            "coding": [
                {
                    "system": "http://snomed.info/sct",
                    "code": snomed_code,
                    "display": snomed_display
                }
            ],
            "text": snomed_display
        },
        "subject": {
            "reference": f"Patient/{patient_id}"
        },
        "performer": [
            {
                "actor": performer_ref
            }
        ],
        "recorder": recorder_ref,
        "performedDateTime": performed_dt,
        "followUp": [
            {
                "text": "Routine follow-up in 2 weeks"
            }
        ],
        "note": [
            {
                "text": note_text
            }
        ]
    }
    return resource


def create_procedure(resource):
    url = f"{PRIMARY_CARE_BASE_URL}/Procedure"
    res = requests.post(url, headers=get_primary_headers(), json=resource, timeout=60)
    try:
        return res.status_code, res.json()
    except ValueError:
        return res.status_code, res.text


if __name__ == "__main__":
    openemr_patient_id, primary_patient_id = load_task1_ids()
    print("OpenEMR Patient ID:", openemr_patient_id)
    print("Primary Care Patient ID:", primary_patient_id)

    print("\nStep 1: Checking procedures in OpenEMR")
    proc_data = get_procedures(openemr_patient_id)

    if not proc_data:
        print("No procedures found in OpenEMR.")
        proc_data = {}

    entries = proc_data.get("entry", [])

    if not entries:
        print("No procedures found in OpenEMR.")
    else:
        print(f"Procedures found in OpenEMR ({len(entries)} total):")
        for i, entry in enumerate(entries, 1):
            resource = entry.get("resource", {})
            proc_id = resource.get("id", "")
            code_text = resource.get("code", {}).get("text", "")
            if not code_text:
                coding = resource.get("code", {}).get("coding", [])
                if coding:
                    code_text = coding[0].get("display", "")
            performed = resource.get("performedDateTime", "")
            enc_ref = ""
            if resource.get("encounter"):
                enc_ref = f"  encounter: {resource['encounter'].get('reference', '')}"
            print(f"  {i}. [{proc_id}] {code_text}  performed: {performed}{enc_ref}")

    existing_proc = find_first_procedure(proc_data)
    extracted = extract_procedure_details(existing_proc)

    if extracted and extracted.get("snomed_code"):
        print("\nUsing procedure from OpenEMR.")
        print(f"  SNOMED [{extracted['snomed_code']}] {extracted['snomed_display']}")
        print(f"  Performed: {extracted['performed']}")
    else:
        print("\nNo procedure found in OpenEMR. Creating a new Clavicle X-ray for the patient.")
        print("  SNOMED [168594001] X-ray of clavicle")

    procedure = build_procedure(primary_patient_id, extracted)

    # Save the Procedure JSON to a file in the task4 package directory
    output_path = Path(__file__).resolve().parent / "procedure.json"
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(procedure, f, indent=2)
    print(f"\nProcedure JSON saved to: {output_path}")

    print("\nJSON Resource\n")
    print(json.dumps(procedure, indent=2))

    status, response = create_procedure(procedure)

    print("\nServer Response")
    print("Status:", status)
    print("Response:", json.dumps(response, indent=2) if isinstance(response, dict) else response)

    if isinstance(response, dict) and response.get("id"):
        print("Procedure ID:", response.get("id"))