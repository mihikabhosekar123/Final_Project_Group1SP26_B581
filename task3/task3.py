# Task 3
import json
import requests
from datetime import datetime, timezone
from pathlib import Path

OPENEMR_BASE_URL = "https://in-info-web20.luddy.indianapolis.iu.edu/apis/default/fhir"
PRIMARY_CARE_BASE_URL = "http://159.203.105.138:8080/fhir"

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
            return ids["openemr_patient_id"], ids["primary_patient_id"], output_file

    raise FileNotFoundError("Task 1 patient IDs were not found.")


def get_openemr_headers():
    return {
        "Accept": "application/fhir+json",
        "Authorization": "Bearer " + load_token()
    }


def get_primary_headers():
    return {
        "Accept": "application/fhir+json",
        "Content-Type": "application/fhir+json"
    }


def save_task1_ids(openemr_patient_id, primary_patient_id):
    output_file = Path(__file__).resolve().parent.parent / "src" / "data" / "new_primary_care_patient_id.txt"
    with open(output_file, "w") as f:
        f.write(f'openemr_patient_id="{openemr_patient_id}"\n')
        f.write(f'primary_patient_id="{primary_patient_id}"\n')


def get_patient(patient_id):
    url = f"{OPENEMR_BASE_URL}/Patient/{patient_id}"
    res = requests.get(url, headers=get_openemr_headers(), timeout=30)
    return res.status_code, res.json()


def get_patient_name(patient):
    # patient full name
    name = patient.get("name", [{}])[0]
    given = " ".join(name.get("given", []))
    family = name.get("family", "")
    return f"{given} {family}".strip() or "N/A"


def build_primary_patient(openemr_patient):
    patient = {
        "resourceType": "Patient",
        "active": True,
        "name": openemr_patient.get("name", []),
        "gender": openemr_patient.get("gender"),
        "birthDate": openemr_patient.get("birthDate")
    }

    if openemr_patient.get("telecom"):
        patient["telecom"] = openemr_patient["telecom"]

    if openemr_patient.get("address"):
        patient["address"] = openemr_patient["address"]

    return {key: value for key, value in patient.items() if value}


def get_primary_patient(patient_id):
    url = f"{PRIMARY_CARE_BASE_URL}/Patient/{patient_id}"
    res = requests.get(url, headers=get_primary_headers(), timeout=30)

    try:
        return res.status_code, res.json()
    except ValueError:
        return res.status_code, res.text


def create_primary_patient(patient_resource):
    url = f"{PRIMARY_CARE_BASE_URL}/Patient"
    res = requests.post(url, headers=get_primary_headers(), json=patient_resource, timeout=60)

    try:
        return res.status_code, res.json()
    except ValueError:
        return res.status_code, res.text


def get_or_create_primary_patient(primary_patient_id, openemr_patient_id, openemr_patient):
    status, response = get_primary_patient(primary_patient_id)

    if status == 200:
        print("Primary Care patient exists:", primary_patient_id)
        return primary_patient_id

    print("Primary Care patient not found:", primary_patient_id)
    print("Creating patient in Primary Care server")

    patient_resource = build_primary_patient(openemr_patient)
    status, response = create_primary_patient(patient_resource)

    print("Create Patient status:", status)
    print("Create Patient response:", json.dumps(response, indent=2) if isinstance(response, dict) else response)

    if status not in (200, 201) or not isinstance(response, dict) or not response.get("id"):
        raise Exception("Primary Care Patient was not found and could not be created")

    new_patient_id = response["id"]
    save_task1_ids(openemr_patient_id, new_patient_id)
    return new_patient_id


def get_observations(patient_id):
    # fetch observations
    url = f"{OPENEMR_BASE_URL}/Observation?patient={patient_id}&_count=100&_sort=-date"
    res = requests.get(url, headers=get_openemr_headers(), timeout=30)
    try:
        return res.status_code, res.json()
    except ValueError:
        return res.status_code, res.text


def find_bp_observation(data):
    # find BP panel
    if not isinstance(data, dict):
        return None
    for entry in data.get("entry", []):
        obs = entry.get("resource", {})
        for coding in obs.get("code", {}).get("coding", []):
            if coding.get("code") == "85354-9":
                return obs
    return None


def extract_bp_values(observation):
    # extract BP values
    if not observation:
        return None, None, None

    systolic = None
    diastolic = None
    effective_dt = observation.get("effectiveDateTime")

    for comp in observation.get("component", []):
        code = comp.get("code", {}).get("coding", [{}])[0].get("code")
        value = comp.get("valueQuantity", {}).get("value")
        if code == "8480-6":
            systolic = value
        elif code == "8462-4":
            diastolic = value

    return systolic, diastolic, effective_dt


def build_bp(patient_id, systolic, diastolic, effective_dt=None):
    if not effective_dt:
        effective_dt = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+00:00")
    return {
        "resourceType": "Observation",
        "meta": {
            "profile": [
                "https://dentalinformatics.online/B581/StructureDefinition/observation-profile"
            ]
        },
        "identifier": [{"system": "urn:uuid", "value": "bp-001"}],
        "status": "final",
        "category": [{
            "coding": [{
                "system": "http://terminology.hl7.org/CodeSystem/observation-category",
                "code": "vital-signs",
                "display": "Vital Signs"
            }],
            "text": "Vital Signs"
        }],
        "code": {
            "coding": [{
                "system": "http://loinc.org",
                "code": "85354-9",
                "display": "Blood pressure systolic & diastolic"
            }],
            "text": "Blood pressure systolic & diastolic"
        },
        "subject": {"reference": f"Patient/{patient_id}"},
        "performer": [{"reference": "Practitioner/8"}],
        "bodySite": {
            "coding": [{
                "system": "http://snomed.info/sct",
                "code": "368209003",
                "display": "Right arm"
            }],
            "text": "Right arm"
        },
        "effectiveDateTime": effective_dt,
        "interpretation": [
            {
                "coding": [
                    {
                        "system": "http://terminology.hl7.org/CodeSystem/v3-ObservationInterpretation",
                        "code": "H",
                        "display": "High"
                    }
                ],
                "text": "High"
            }
        ],
        "component": [
            {
                "code": {
                    "coding": [{
                        "system": "http://loinc.org",
                        "code": "8480-6",
                        "display": "Systolic blood pressure"
                    }],
                    "text": "Systolic blood pressure"
                },
                "valueQuantity": {
                    "value": systolic,
                    "unit": "mmHg",
                    "system": "http://unitsofmeasure.org",
                    "code": "mm[Hg]"
                },
                "interpretation": [
                    {
                        "coding": [
                            {
                                "system": "http://terminology.hl7.org/CodeSystem/v3-ObservationInterpretation",
                                "code": "H",
                                "display": "High"
                            }
                        ],
                        "text": "High"
                    }
                ]
            },
            {
                "code": {
                    "coding": [{
                        "system": "http://loinc.org",
                        "code": "8462-4",
                        "display": "Diastolic blood pressure"
                    }],
                    "text": "Diastolic blood pressure"
                },
                "valueQuantity": {
                    "value": diastolic,
                    "unit": "mmHg",
                    "system": "http://unitsofmeasure.org",
                    "code": "mm[Hg]"
                },
                "interpretation": [
                    {
                        "coding": [
                            {
                                "system": "http://terminology.hl7.org/CodeSystem/v3-ObservationInterpretation",
                                "code": "H",
                                "display": "High"
                            }
                        ],
                        "text": "High"
                    }
                ]
            }
        ]
    }


def create_observation(resource):
    url = f"{PRIMARY_CARE_BASE_URL}/Observation"
    res = requests.post(url, headers=get_primary_headers(), json=resource, timeout=60)

    try:
        return res.status_code, res.json()
    except ValueError:
        return res.status_code, res.text


if __name__ == "__main__":
    openemr_patient_id, primary_patient_id, id_source = load_task1_ids()

    print("OpenEMR Patient ID:", openemr_patient_id)
    print("Primary Care Patient ID:", primary_patient_id)

    patient_status, patient = get_patient(openemr_patient_id)

    if patient_status != 200:
        print("OpenEMR patient fetch failed")
        print("Status:", patient_status)
        exit()

    print("\nPatient Details Fetched From OpenEMR")
    print("Patient Name:", get_patient_name(patient))
    print("Birth Date:", patient.get("birthDate", "N/A"))
    print("Gender:", patient.get("gender", "N/A"))

    primary_patient_id = get_or_create_primary_patient(
        primary_patient_id,
        openemr_patient_id,
        patient
    )

    status, data = get_observations(openemr_patient_id)

    if status != 200:
        print("OpenEMR Observation fetch failed, Status:", status)
        exit()

    # all observations
    entries = data.get("entry", [])
    print(f"\n--- All Observations in OpenEMR ({len(entries)} found) ---")
    for i, entry in enumerate(entries, 1):
        obs = entry["resource"]
        codings = obs.get("code", {}).get("coding", [])
        code_text = obs.get("code", {}).get("text", "")
        loincs = ", ".join(c.get("code", "?") for c in codings)
        displays = ", ".join(c.get("display", "") for c in codings if c.get("display"))
        label = displays or code_text or loincs
        vq = obs.get("valueQuantity", {})
        val_str = f"{vq.get('value')} {vq.get('unit')}" if vq.get("value") is not None else ""
        print(f"  {i:2d}. LOINC [{loincs}] {label} {val_str}")

    print()

    # find BP panel
    existing_bp = find_bp_observation(data)

    if existing_bp:
        print("Blood Pressure Observation (85354-9) found in OpenEMR")
        print("  OpenEMR Observation ID:", existing_bp.get("id"))
        print("  Effective:", existing_bp.get("effectiveDateTime", "N/A"))
    else:
        print("No Blood Pressure Observation found in OpenEMR")

    systolic, diastolic, obs_effective_dt = extract_bp_values(existing_bp)

    if systolic is None or diastolic is None:
        effective_dt = "2024-06-03T09:20:43+00:00"
    else:
        effective_dt = obs_effective_dt

    # Override BP values
    systolic = 130
    diastolic = 90

    print(f"  Systolic: {systolic} mmHg | Diastolic: {diastolic} mmHg | Effective: {effective_dt}")

    bp = build_bp(primary_patient_id, systolic, diastolic, effective_dt)

    # save observation
    output_path = Path(__file__).resolve().parent / "bp_observation.json"
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(bp, f, indent=2)
    print(f"\nObservation JSON saved to: {output_path}")

    print("\nJSON Resource\n")
    print(json.dumps(bp, indent=2))

    status, response = create_observation(bp)

    print("\nServer Response")
    print("Status:", status)
    print("Response:", json.dumps(response, indent=2) if isinstance(response, dict) else response)

    if isinstance(response, dict) and response.get("id"):
        print("Observation ID:", response.get("id"))