from typing import Dict, Any
from pathlib import Path
from datetime import date
import requests
import json


OPENEMR_BASE_URL = "https://in-info-web20.luddy.indianapolis.iu.edu/apis/default/fhir"

PRIMARY_CARE_BASE_URL = "http://159.203.105.138:8080/fhir"

HERMES_BASE_URL = "http://159.203.121.13:8080/v1/snomed"


ID_OUTPUT_FILE = Path(__file__).resolve().parent.parent / "data" / "task1_parent_output.txt"

PATIENT_ID_FILE = Path(__file__).resolve().parent.parent / "src" / "data" / "new_primary_care_patient_id.txt"


def load_openemr_patient_id():
    # Read the OpenEMR patient ID from the saved file
    with open(PATIENT_ID_FILE) as f:
        for line in f:
            if "openemr_patient_id" in line and "=" in line:
                return line.strip().split("=", 1)[1].strip().strip('"').strip("'")
    raise ValueError(f"openemr_patient_id not found in {PATIENT_ID_FILE}")


def load_token():
    token_path = Path(__file__).resolve().parent.parent / "src" / "data" / "access_token.json"
    with open(token_path) as f:
        return json.load(f)["access_token"]


def openemr_headers():
    return {
        "Accept": "application/fhir+json",
        "Authorization": f"Bearer {load_token()}"
    }


def fhir_headers():
    return {
        "Accept": "application/fhir+json",
        "Content-Type": "application/fhir+json"
    }


def get_json(response):
    try:
        return response.status_code, response.json()
    except ValueError:
        return response.status_code, response.text


def search_patient(given=None, family=None, birthdate=None, gender=None):
    url = f"{OPENEMR_BASE_URL}/Patient"
    params = {}
    if given:
        params["given"] = given
    if family:
        params["family"] = family
    if birthdate:
        params["birthdate"] = birthdate
    if gender:
        params["gender"] = gender
    response = requests.get(url, headers=openemr_headers(), params=params, timeout=30)
    return get_json(response)


def get_patient_by_id(patient_id):
    url = f"{OPENEMR_BASE_URL}/Patient/{patient_id}"
    response = requests.get(url, headers=openemr_headers(), timeout=30)
    return get_json(response)


def find_exact_patient(bundle, given, family, birthdate):
    for entry in bundle.get("entry", []):
        patient = entry.get("resource", {})
        name = patient.get("name", [{}])[0]
        if (
            given in name.get("given", [])
            and family == name.get("family", "")
            and birthdate == patient.get("birthDate", "")
        ):
            return patient
    return None


def get_patient_conditions(patient_id):
    url = f"{OPENEMR_BASE_URL}/Condition"
    params = {
        "patient": patient_id,        # FHIR search param: filter by patient
        "_sort": "-_lastUpdated",      # FHIR search param: newest conditions first
        "_count": "50"                 # FHIR search param: page size
    }
    response = requests.get(url, headers=openemr_headers(), params=params, timeout=30)
    return get_json(response)


def get_all_conditions():
    url = f"{OPENEMR_BASE_URL}/Condition"
    response = requests.get(url, headers=openemr_headers(), timeout=30)
    return get_json(response)


def get_snomed_condition(conditions_bundle):
    for entry in conditions_bundle.get("entry", []):
        condition = entry.get("resource", {})
        code = condition.get("code", {})
        for coding in code.get("coding", []):
            system = coding.get("system", "").lower()
            if "snomed" in system:
                return (
                    condition,
                    coding.get("code"),
                    coding.get("display") or code.get("text")
                )
    return None, None, None


def find_patient_with_snomed_condition():
    # Step 1: Load the OpenEMR patient ID from the saved file
    openemr_patient_id = load_openemr_patient_id()
    print("OpenEMR patient ID loaded from file:", openemr_patient_id)
    # Step 2: Fetch the patient resource by ID to extract name, DOB, gender
    status, patient = get_patient_by_id(openemr_patient_id)
    print("Patient fetch by ID status:", status)
    if status != 200 or not isinstance(patient, dict):
        raise Exception(f"Could not retrieve patient {openemr_patient_id} from OpenEMR.")
    name_obj = patient.get("name", [{}])[0]
    given    = name_obj.get("given", [""])[0]
    family   = name_obj.get("family", "")
    birthdate = patient.get("birthDate", "")
    gender    = patient.get("gender", "")
    print(f"Patient: {given} {family}, DOB: {birthdate}, Gender: {gender}")
    # Step 3: Show FHIR search parameters by searching for the patient by name, birthdate, and gender
    print("\n--- FHIR Search Parameters Demo ---")
    status_search, search_bundle = search_patient(
        given=given,
        family=family,
        birthdate=birthdate,
        gender=gender
    )
    print(f"Search params used: given={given}, family={family}, birthdate={birthdate}, gender={gender}")
    print(f"Filtered patient search status: {status_search}")
    total = search_bundle.get("total", 0) if isinstance(search_bundle, dict) else 0
    print(f"Patients matching search: {total}")
    # Step 4: Get the patient's conditions using the patient ID and sort by most recent
    status, conditions_bundle = get_patient_conditions(openemr_patient_id)
    print(f"Conditions search params used: patient={openemr_patient_id}")
    print(f"Condition search status: {status}")
    if status != 200 or not isinstance(conditions_bundle, dict):
        raise Exception("Could not retrieve conditions for patient.")
    # Print all conditions found
    entries = conditions_bundle.get("entry", [])
    print(f"Found {len(entries)} condition(s):")
    for e in entries:
        c = e.get("resource", {})
        print(f"  - {c.get('code', {}).get('text', 'No text')}")
    # Check if any condition already has a SNOMED coding attached
    condition, snomed_id, snomed_term = get_snomed_condition(conditions_bundle)
    if condition:
        print(f"SNOMED-coded condition found: {snomed_term} ({snomed_id})")
        return patient, condition, snomed_id, snomed_term
    print("No SNOMED coding found on conditions. Searching Hermes by condition name.")
    # List of preferred chronic conditions to look for first
    # If the patient has one of these, it is selected before checking other conditions
    PREFERRED_CONDITIONS = [
        "essential hypertension",
        "hypertension",
        "type 2 diabetes",
        "diabetes mellitus",
        "asthma",
        "osteoarthritis",
        "major depressive disorder",
        "generalized anxiety disorder",
        "gastroesophageal reflux disease",
    ]
    # First pass: look for a preferred condition by name
    for entry in entries:
        cond = entry.get("resource", {})
        text = cond.get("code", {}).get("text", "")
        if text.lower() in PREFERRED_CONDITIONS:
            snomed_id, snomed_term = search_snomed_by_term(text)
            if snomed_id:
                print(f"Selected preferred condition '{text}' -> SNOMED {snomed_id} ({snomed_term})")
                return patient, cond, snomed_id, snomed_term
    # Second pass: try the first condition that Hermes can resolve
    for entry in entries:
        cond = entry.get("resource", {})
        text = cond.get("code", {}).get("text", "")
        if not text:
            continue
        snomed_id, snomed_term = search_snomed_by_term(text)
        if snomed_id:
            print(f"Hermes resolved '{text}' -> SNOMED {snomed_id} ({snomed_term})")
            return patient, cond, snomed_id, snomed_term
        else:
            print(f"  No Hermes match for: {text}")
    raise Exception(
        "No condition for this patient could be resolved to a SNOMED concept via Hermes."
    )


def search_snomed_by_term(term):
    # Search Hermes for a SNOMED concept ID for the given condition term
    import re
    # Remove trailing SNOMED semantic tags like "(disorder)" or "(situation)" from the term
    clean = re.sub(r"\s*\([^)]+\)\s*$", "", term).strip()
    if not clean:
        return None, None
    url = f"{HERMES_BASE_URL}/search"
    # Use Hermes to search for the SNOMED concept, constrained to the disorder hierarchy
    params = {
        "s": clean,
        "constraint": "<< 64572001",
        "maxHits": 1
    }
    try:
        response = requests.get(url, params=params, timeout=30)
        if response.status_code != 200:
            return None, None
        results = response.json()
        if results:
            first = results[0]
            return str(first["conceptId"]), first.get("preferredTerm") or first.get("term")
    except Exception:
        pass
    return None, None


def get_parent_concept(concept_id):
    # Find the parent SNOMED concept using Hermes ECL (>! means immediate parent)
    url = f"{HERMES_BASE_URL}/search"
    params = {
        "constraint": f">! {concept_id}",
        "maxHits": 1
    }
    response = requests.get(url, params=params, timeout=60)
    status, body = get_json(response)
    if status != 200 or not isinstance(body, list) or not body:
        return None, None
    parent = body[0]
    parent_id = str(parent["conceptId"])
    parent_term = parent.get("preferredTerm") or parent.get("term")
    return parent_id, parent_term


def build_primary_patient(source_patient: Dict[str, Any]):
    # Build a Patient resource for the Primary Care server using OpenEMR data
    # --- identifiers ---
    identifiers = []
    for id_obj in source_patient.get("identifier", []):
        identifiers.append({
            "use": id_obj.get("use", "official"),
            "type": id_obj.get("type", {}),
            "system": id_obj.get("system", "Unknown"),
            "value": id_obj.get("value", "Unknown")
        })
    # Include the OpenEMR internal ID as a secondary identifier
    identifiers.append({
        "use": "secondary",
        "system": "http://openemr.local/patient-id",
        "value": source_patient.get("id", "Unknown")
    })
    # --- names ---
    names = []
    for n in source_patient.get("name", []):
        names.append({
            "use": n.get("use", "official"),
            "family": n.get("family", "Unknown"),
            "given": n.get("given") or ["Unknown"]
        })
    if not names:
        names = [{"use": "official", "family": "Unknown", "given": ["Unknown"]}]
    # --- addresses ---
    addresses = []
    for addr in source_patient.get("address", []):
        addresses.append({
            "use": addr.get("use") or "home",
            "type": addr.get("type") or "both",
            "line": addr.get("line") or ["Unknown"],
            "city": addr.get("city") or "Unknown",
            "district": addr.get("district") or "Unknown",
            "state": addr.get("state") or "Unknown",
            "postalCode": addr.get("postalCode") or "Unknown",
            "period": addr.get("period", {})
        })
    if not addresses:
        addresses = [{
            "use": "home", "type": "both",
            "line": ["Unknown"], "city": "Unknown",
            "district": "Unknown", "state": "Unknown",
            "postalCode": "Unknown", "period": {}
        }]
    # --- telecoms ---
    telecoms = []
    for t in source_patient.get("telecom", []):
        # system must be a valid FHIR ContactPointSystem code
        system = t.get("system")
        if system:
            telecoms.append({
                "system": system,
                "value": t.get("value", "Unknown"),
                "use": t.get("use", "home")
            })
    result = {
        "resourceType": "Patient",
        "meta": {
            "profile": [
                "https://dentalinformatics.online/B581/StructureDefinition/patient-profile"
            ]
        },
        "active": source_patient.get("active", True),
        "identifier": identifiers,
        "name": names,
        "gender": source_patient.get("gender", "unknown"),
        "birthDate": source_patient.get("birthDate", "Unknown"),
        "deceasedBoolean": source_patient.get("deceasedBoolean", False),
        "address": addresses
    }
    if telecoms:
        result["telecom"] = telecoms
    return result


def create_primary_patient(patient_resource):
    url = f"{PRIMARY_CARE_BASE_URL}/Patient"
    response = requests.post(
        url,
        headers=fhir_headers(),
        json=patient_resource,
        timeout=60
    )
    return get_json(response)


def build_primary_condition(primary_patient_id, parent_id, parent_term, condition=None):
    onset_dt = None
    if condition:
        onset_dt = condition.get("onsetDateTime") or condition.get("recordedDate")
    if not onset_dt:
        onset_dt = date.today().isoformat()
    return {
        "resourceType": "Condition",
        "meta": {
            "profile": [
                "https://dentalinformatics.online/B581/StructureDefinition/condition-profile"
            ]
        },
        "clinicalStatus": {
            "coding": [
                {
                    "system": "http://terminology.hl7.org/CodeSystem/condition-clinical",
                    "code": "active",
                    "display": "Active"
                }
            ]
        },
        "verificationStatus": {
            "coding": [
                {
                    "system": "http://terminology.hl7.org/CodeSystem/condition-ver-status",
                    "code": "confirmed",
                    "display": "Confirmed"
                }
            ]
        },
        "category": [
            {
                "coding": [
                    {
                        "system": "http://terminology.hl7.org/CodeSystem/condition-category",
                        "code": "problem-list-item",
                        "display": "Problem List Item"
                    }
                ],
                "text": "Problem List Item"
            }
        ],
        "severity": {
            "coding": [
                {
                    "system": "http://snomed.info/sct",
                    "code": "6736007",
                    "display": "Moderate severity"
                }
            ],
            "text": "Moderate"
        },
        "code": {
            "coding": [
                {
                    "system": "http://snomed.info/sct",
                    "code": parent_id,
                    "display": parent_term
                }
            ],
            "text": parent_term
        },
        "bodySite": [
            {
                "coding": [
                    {
                        "system": "http://snomed.info/sct",
                        "code": "113257007",
                        "display": "Cardiovascular system structure"
                    }
                ],
                "text": "Cardiovascular system"
            }
        ],
        "subject": {
            "reference": f"Patient/{primary_patient_id}"
        },
        "onsetDateTime": onset_dt
    }


def create_primary_condition(condition_resource):
    url = f"{PRIMARY_CARE_BASE_URL}/Condition"
    response = requests.post(
        url,
        headers=fhir_headers(),
        json=condition_resource,
        timeout=60
    )
    return get_json(response)


def save_output(openemr_patient_id, primary_patient_id, snomed_id, snomed_term, parent_id, parent_term):
    output_path = ID_OUTPUT_FILE
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w") as f:
        f.write(f"openemr_patient_id={openemr_patient_id}\n")
        f.write(f"primary_patient_id={primary_patient_id}\n")
        f.write(f"snomed_concept_id={snomed_id}\n")
        f.write(f"snomed_term={snomed_term}\n")
        f.write(f"parent_concept_id={parent_id}\n")
        f.write(f"parent_term={parent_term}\n")


def main():
    patient, condition, snomed_id, snomed_term = find_patient_with_snomed_condition()
    print("\nSelected OpenEMR Patient ID:", patient["id"])
    print("Selected clinical condition:", snomed_term)
    print("SNOMED concept ID:", snomed_id)
    parent_id, parent_term = get_parent_concept(snomed_id)
    if not parent_id or not parent_term:
        raise Exception("No parent concept found from Hermes")
    print("Parent concept ID:", parent_id)
    print("Parent term:", parent_term)
    primary_patient = build_primary_patient(patient)
    status, created_patient = create_primary_patient(primary_patient)
    print("\nCreate Patient status:", status)
    print("Create Patient response:", created_patient)
    if not isinstance(created_patient, dict) or not created_patient.get("id"):
        raise Exception("Primary Care Patient was not created")
    primary_patient_id = created_patient["id"]
    print("Created Primary Care Patient ID:", primary_patient_id)
    primary_condition = build_primary_condition(
        primary_patient_id,
        parent_id,
        parent_term,
        condition=condition
    )
    status, created_condition = create_primary_condition(primary_condition)
    print("\nCreate Condition status:", status)
    print("Create Condition response:", created_condition)
    save_output(
        patient["id"],
        primary_patient_id,
        snomed_id,
        snomed_term,
        parent_id,
        parent_term
    )
    print("\nTASK 1 - PARENT COMPLETED")
    print("Output saved to:", str(ID_OUTPUT_FILE))


if __name__ == "__main__":
    main()