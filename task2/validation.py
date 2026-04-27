# Validation Task 2
import requests
import json
from pathlib import Path
from typing import Dict, Any

PRIMARY_CARE_BASE_URL = "http://159.203.105.138:8080/fhir"
HERMES_BASE_URL       = "http://159.203.121.13:8080/v1/snomed"

TASK1_OUTPUT_FILE = Path(__file__).resolve().parent.parent / "data" / "task1_parent_output.txt"

CONDITION_PROFILE = "https://dentalinformatics.online/B581/StructureDefinition/condition-profile"


def get_headers():
    return {
        "Accept": "application/fhir+json",
        "Content-Type": "application/fhir+json"
    }


def load_task1_ids():
    """Read IDs and SNOMED details written by task1_parent.py."""
    ids = {}
    with open(TASK1_OUTPUT_FILE) as f:
        for line in f:
            if "=" in line:
                k, v = line.strip().split("=", 1)
                ids[k] = v.strip().strip('"').strip("'")
    return ids


def find_child_concept(concept_id: str):
    """Find the immediate child SNOMED concept using Hermes ECL (<! means immediate child)."""
    url = f"{HERMES_BASE_URL}/search"
    params = {"constraint": f"<! {concept_id}", "maxHits": 1}
    response = requests.get(url, params=params, timeout=30)
    if response.status_code != 200:
        return None, None
    results = response.json()
    if results:
        child = results[0]
        return str(child.get("conceptId", "")), child.get("preferredTerm") or child.get("term", "")
    return None, None


def get_conditions_for_patient(patient_id: str) -> Dict[str, Any]:
    """Fetch all conditions for a patient from the Primary Care FHIR server."""
    url = f"{PRIMARY_CARE_BASE_URL}/Condition?patient={patient_id}"
    response = requests.get(url, headers=get_headers(), timeout=30)
    if response.status_code != 200:
        raise Exception(f"Could not fetch conditions for patient {patient_id}: {response.status_code}")
    return response.json()


def validate_resource(resource_type: str, resource_body: Dict[str, Any]):
    url = f"{PRIMARY_CARE_BASE_URL}/{resource_type}/$validate"
    response = requests.post(url, headers=get_headers(), json=resource_body, timeout=30)
    try:
        return response.status_code, response.json()
    except Exception:
        return response.status_code, response.text


if __name__ == "__main__":
    # Load IDs and SNOMED concept from Task 1 output file
    ids = load_task1_ids()
    primary_patient_id = ids.get("primary_patient_id")
    snomed_concept_id  = ids.get("snomed_concept_id")
    snomed_term        = ids.get("snomed_term")

    print(f"Loaded primary_patient_id: {primary_patient_id}")
    print(f"Loaded SNOMED concept: {snomed_term} ({snomed_concept_id})")

    # Look up the child SNOMED concept via Hermes
    print(f"\nLooking up child concept for SNOMED {snomed_concept_id} via Hermes...")
    child_id, child_term = find_child_concept(snomed_concept_id)
    if not child_id:
        raise Exception(f"No child concept found for SNOMED {snomed_concept_id}")
    print(f"Child concept: {child_term} ({child_id})")

    # Fetch all conditions for this patient from Primary Care server
    print(f"\nFetching conditions for patient {primary_patient_id} from Primary Care server...")
    conditions_bundle = get_conditions_for_patient(primary_patient_id)
    entries = conditions_bundle.get("entry", [])
    print(f"Found {len(entries)} condition(s) on Primary Care server")

    # Find the condition that uses the child SNOMED concept code
    child_condition = None
    for entry in entries:
        cond = entry.get("resource", {})
        for coding in cond.get("code", {}).get("coding", []):
            if coding.get("code") == child_id:
                child_condition = cond
                break
        if child_condition:
            break

    if child_condition:
        print(f"Found child condition on Primary Care server: {child_condition.get('id')}")
        # Ensure the dental informatics profile is present in meta
        child_condition.setdefault("meta", {})
        cond_profiles = child_condition["meta"].setdefault("profile", [])
        if CONDITION_PROFILE not in cond_profiles:
            cond_profiles.append(CONDITION_PROFILE)
    else:
        # If not yet on server, build the resource from Hermes data for validation demo
        print("Child condition not found on server. Building from Hermes data for validation.")
        child_condition = {
            "resourceType": "Condition",
            "meta": {"profile": [CONDITION_PROFILE]},
            "clinicalStatus": {
                "coding": [{"system": "http://terminology.hl7.org/CodeSystem/condition-clinical",
                            "code": "active", "display": "Active"}]
            },
            "verificationStatus": {
                "coding": [{"system": "http://terminology.hl7.org/CodeSystem/condition-ver-status",
                            "code": "confirmed", "display": "Confirmed"}]
            },
            "category": [{
                "coding": [{"system": "http://terminology.hl7.org/CodeSystem/condition-category",
                            "code": "problem-list-item", "display": "Problem List Item"}],
                "text": "Problem List Item"
            }],
            "code": {
                "coding": [{"system": "http://snomed.info/sct",
                            "code": child_id, "display": child_term}],
                "text": child_term
            },
            "subject": {"reference": f"Patient/{primary_patient_id}"}
        }

    # Add a minimal narrative to satisfy the dom-6 best-practice constraint.
    if "text" not in child_condition:
        child_condition["text"] = {
            "status": "generated",
            "div": "<div xmlns=\"http://www.w3.org/1999/xhtml\">Condition resource</div>"
        }

    # --- Validate the child Condition ---
    condition_status, condition_result = validate_resource("Condition", child_condition)
    print("\nChild Condition validation status:", condition_status)